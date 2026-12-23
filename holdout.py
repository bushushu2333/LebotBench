"""Unscored end-to-end check for LebotBench. No network or user repository.

Each ticket fixes one half-open interval in a synthetic scheduling package.
A red test is required before editing. A green run must import the ZIP build.
Timings include all setup, both clean interpreter starts, verification and cleanup.
"""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

_MODULES = 24
_RULES = 10
_BAD = 173
_TOTAL = _MODULES * _RULES

# This file is executed by two separate isolated Python interpreters.
_TESTS = """\
import importlib
import io
import json
import sys
import unittest
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))

class TestSchedule(unittest.TestCase):
    pass

def check(rule, start, stop):
    def test(self):
        # Build the oracle from range membership, not the source predicate.
        window = range(start, stop)
        actual = [rule(m) for m in range(1440)]
        expected = [m in window for m in range(1440)]
        self.assertEqual(actual, expected)
    return test

for i in range(MODULES):
    mod = importlib.import_module(f"shift_{i:02d}")
    if Path(mod.__file__).parent != root:
        raise RuntimeError("Unexpected import location")
    for j in range(RULES):
        index = i * RULES + j
        start = (index * 31) % 1024
        stop = start + 60 + index % 180
        fn = getattr(mod, f"active_{index:03d}")
        setattr(TestSchedule, f"test_{index:03d}", check(fn, start, stop))

suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSchedule)
outcome = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
print(json.dumps([outcome.testsRun, [t.id().split(".")[-1] for t, _ in outcome.failures],
                  len(outcome.errors), len(outcome.skipped)]))
sys.exit(0 if outcome.wasSuccessful() else 1)
"""


def _source(module, broken):
    lines = []
    for idx in range(module * _RULES, (module + 1) * _RULES):
        start = (idx * 31) % 1024
        stop = start + 60 + idx % 180
        op = "<=" if broken and idx == _BAD else "<"
        lines.append(
            f'def active_{idx:03d}(minute):\n'
            f'    """Minute {start} through {stop - 1}, inclusive."""\n'
            f'    return {start} <= minute {op} {stop}\n'
        )
    return "\n".join(lines).encode("ascii")


def _verify(root, artifact, expected_failures):
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-S", "-X", "utf8",
         "check_build.py", artifact],
        cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=45,
    )
    expected = [_TOTAL, expected_failures, 0, 0]
    if proc.returncode != int(bool(expected_failures)) or not proc.stdout.strip():
        raise RuntimeError(f"Test process failed ({proc.returncode}) "
                           f"{proc.stderr[-700:]!r} {proc.stdout[-200:]!r}")
    result = json.loads(proc.stdout)
    if result != expected:
        raise RuntimeError(f"Unexpected test result {result!r}, expected {expected!r}")
    return result[1]


def _ticket():
    with tempfile.TemporaryDirectory(prefix="lebot-ticket-") as temp:
        root = Path(temp)
        package = root / "src"
        package.mkdir()
        for i in range(_MODULES):
            (package / f"shift_{i:02d}.py").write_bytes(_source(i, broken=True))
        header = f"MODULES = {_MODULES}\nRULES = {_RULES}\n"
        (root / "check_build.py").write_bytes((header + _TESTS).encode("ascii"))

        failed, = _verify(root, "src", [f"test_{_BAD:03d}"])
        symbol = failed.replace("test_", "def active_").encode("ascii") + b"("
        files = sorted(package.glob("*.py"))
        matches = [file for file in files if symbol in file.read_bytes()]
        if len(matches) != 1:
            raise RuntimeError("Ambiguous fault location")
        target = matches[0]
        before = target.read_bytes()
        if before.count(b"minute <= ") != 1:
            raise RuntimeError("Unexpected boundary predicate")
        target.write_bytes(before.replace(b"minute <= ", b"minute < "))

        archive = root / "shifts.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6) as build:
            for file in files:
                build.writestr(file.name, file.read_bytes())
        with zipfile.ZipFile(archive) as build:
            if build.namelist() != [f"shift_{i:02d}.py" for i in range(_MODULES)]:
                raise RuntimeError("Incorrect package manifest")
            for i, name in enumerate(build.namelist()):
                if build.read(name) != _source(i, broken=False):
                    raise RuntimeError(f"Unexpected contents in {name}")
        _verify(root, archive.name, [])


def measure():
    """Wall time in ms for one ticket, then a batch of four simultaneous tickets."""
    start = time.perf_counter_ns()
    _ticket()
    split = time.perf_counter_ns()
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(_ticket) for _ in range(4)]
        for job in jobs:
            job.result()
    end = time.perf_counter_ns()
    return {"solo_ms": (split - start) / 1e6, "team_ms": (end - split) / 1e6}


if __name__ == "__main__":
    print(json.dumps(measure()))
