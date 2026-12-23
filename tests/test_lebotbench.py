"""Offline regression tests. No benchmark, browser, network or private fixtures."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from html import escape
from io import StringIO
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    import legacy as main
    import scoring
finally:
    sys.path.pop(0)

SOURCE = ROOT / "base.json"


def sample():
    """Turn the bundled first session into a synthetic seven-round client run."""
    data = json.loads(SOURCE.read_bytes())
    for field in ("second_session", "calibration_note", "reference_points"):
        data.pop(field, None)
    data.update(label="sample", started="2000-01-01T00:00:00Z", finished="2000-01-01T00:01:00Z")
    data["environment"].update(cpu="Example CPU", os="Example OS", version="1.0", arch="sample")
    return data


class PowerInfo(unittest.TestCase):
    def test_power_names(self):
        from main import windows_power
        self.assertEqual(windows_power('{381B4222-F694-41F0-9685-FF5BB260DF2E}'), '平衡')
        self.assertEqual(windows_power(''), '未测')
        self.assertEqual(windows_power('My custom scheme'), '其他')


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.reference, self.digest = main.load_base(SOURCE)
        self.data = sample()

    def test_pooled_reference_is_one_million(self):
        source = json.loads(SOURCE.read_bytes())
        self.assertEqual(self.digest, sha256(SOURCE.read_bytes()).hexdigest())
        self.assertEqual([r["index"] for r in self.reference["rounds"]], list(range(1, 15)))
        # Every reference round has equal weight, even across sessions.
        rows = source["rounds"] + source["second_session"]["rounds"]
        center = tuple(statistics.median(column) for column in zip(*map(scoring.vector, rows)))
        self.assertEqual(scoring.center(list(map(scoring.vector, self.reference["rounds"]))), center)
        self.assertEqual(scoring.score(center, center), 1_000_000)
        self.assertAlmostEqual(scoring.score([2 * x for x in center], center), 2_000_000)
        for i, weight in enumerate((30, 25, 20, 15, 10)):
            with self.subTest(dimension=i):
                faster = list(center)
                faster[i] *= 2
                self.assertAlmostEqual(scoring.score(faster, center), 1_000_000 * 2 ** (weight / 100))

    def test_warmup_and_validation_tickets_are_not_scored(self):
        initial = main.summarize(self.data, self.reference, self.digest)
        self.assertEqual(len(initial["round_scores"]), 7)
        self.assertEqual(initial["verified_tasks"], 7 * (160 + 192 + 384 + 512 + 768 + 1024))
        self.assertEqual(initial["reference_sha256"], self.digest)
        self.data["warmup"]["browser_ms"] *= 50
        for row in self.data["rounds"]:
            row["holdout"]["team_ms"] *= 10
        updated = main.summarize(self.data, self.reference, self.digest)
        self.assertEqual(updated["score"], initial["score"])
        self.assertAlmostEqual(updated["four_tickets_ms"], 10 * initial["four_tickets_ms"])

    def test_runtime_mismatch_is_marked(self):
        self.data["environment"]["python"] = "99.0.0"
        with self.assertRaises(ValueError):
            scoring.verify(self.data, self.reference)
        result = main.summarize(self.data, self.reference, self.digest)
        self.assertEqual(result["status"], "体验分")
        self.assertTrue(any("Python" in note for note in result["notes"]))

    def test_incomplete_or_invalid_measurements_rejected(self):
        for path, bad in [
            (("fingerprint",), "invalid"),
            (("warmup",), None),
            (("rounds",), self.data["rounds"][:6]),
            (("rounds", 1, "index"), 1),
            (("rounds", 0, "levels", "32", "missed"), 1),
            (("rounds", 0, "levels", "8", "tps"), 1.234),
            (("rounds", 0, "levels", "1", "p95_ms"), 0),
            (("rounds", 0, "code_ms"), False),
            (("rounds", 0, "rag_ms"), math.nan),
            (("rounds", 0, "browser_ms"), math.inf),
            (("rounds", 0, "holdout", "solo_ms"), -1),
            (("idle_window_busy_pct", 0), 101),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                broken = deepcopy(self.data)
                obj = broken
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = bad
                main.summarize(broken, self.reference, self.digest)

    def test_malformed_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "base.json"
            with self.assertRaises(ValueError):
                main.load_base(ref)
            for key, value in [("calibration_note", 3), ("reference_points", [{"name": "X", "score": 0}]),
                               ("reference_points", [{"name": 42, "score": 123}])]:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    data = json.loads(SOURCE.read_bytes())
                    data[key] = value
                    ref.write_text(json.dumps(data), encoding="utf-8")
                    main.load_base(ref)
            data = json.loads(SOURCE.read_bytes())
            data["second_session"]["rounds"].pop()
            ref.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                main.load_base(ref)

    def test_report_escapes_machine_reference_and_note_text(self):
        summary = main.summarize(self.data, self.reference, self.digest)
        tag = '<script>test("A&B")</script>'
        self.data["environment"].update(cpu="cpu" + tag, browser="browser" + tag)
        summary.update(calibration_note="ref" + tag, notes=["note" + tag])
        html = main.render(self.data, summary, [{"name": "point" + tag, "score": 1}])
        self.assertNotIn(tag, html)
        for prefix in ("cpu", "browser", "ref", "note", "point"):
            self.assertIn(prefix + escape(tag), html)
        self.assertIn("default-src 'none'", html)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name).resolve() / "本机 # 1"
        self.here.mkdir()
        (self.here / "base.json").write_bytes(SOURCE.read_bytes())
        self.default = self.here / "results"

    def launch(self, *args, outcome=True, parent=None):
        """Mock both workload execution and the OS browser dispatch."""
        folder = parent or self.default
        observed = []

        def open_report(url, *unused, **kwargs):
            ready = [p.resolve().as_uri() for p in folder.glob("*/LebotBench.html")
                     if p.is_file() and p.with_name("result.json").is_file()]
            observed.append((url, ready))
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        output = StringIO()
        with (patch.object(main, "HERE", self.here),
              patch.object(sys, "argv", ["main.py", *args]),
              patch.object(main.browserbench, "_browser", return_value="dummy"),
              patch.object(main.bench, "run", return_value=sample()) as run,
              patch.dict(main.os.environ, {"DISPLAY": ":test", "SSH_CONNECTION": ""}),
              patch("webbrowser.open", side_effect=open_report),
              redirect_stdout(output)):
            main.main()
        run.assert_called_once_with("local", 7, 0, 32)
        reports = list(folder.glob("*/LebotBench.html"))
        self.assertEqual(len(reports), 1)
        report = reports[0]
        record = json.loads(report.with_name("result.json").read_bytes())
        self.assertEqual(len(record["rounds"]), 7)
        self.assertIn(f"{record['summary']['score']:,}", report.read_text(encoding="utf-8"))
        self.assertIn(str(report), output.getvalue())
        return report, observed

    def test_default_opens_local_url_only_after_both_files_exist(self):
        report, opened = self.launch()
        uri = report.resolve().as_uri()
        self.assertEqual(opened, [(uri, [uri])])

    def test_no_display_in_ssh_session_skips_browser(self):
        with (patch.dict(main.os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": "", "SSH_CONNECTION": "test"}),
              patch("webbrowser.open") as browser):
            self.assertFalse(main.open_report(self.here / "LebotBench.html"))
            browser.assert_not_called()

    def test_no_open_keeps_reports(self):
        _, opened = self.launch("--no-open")
        self.assertEqual(opened, [])

    def test_custom_output_parent(self):
        destination = self.here / "new folder" / "报告 #2"
        report, opened = self.launch("--output-dir", str(destination), parent=destination)
        self.assertFalse(self.default.exists())
        self.assertEqual(report.parent.parent, destination)
        self.assertEqual(opened[0][0], report.resolve().as_uri())

    def test_browser_returns_false_without_losing_saved_files(self):
        report, opened = self.launch(outcome=False)
        self.assertEqual(opened[0][0], report.resolve().as_uri())

    def test_browser_raises_without_losing_saved_files(self):
        report, opened = self.launch(outcome=OSError("mock browser unavailable"))
        self.assertEqual(opened[0][0], report.resolve().as_uri())


if __name__ == "__main__":
    unittest.main()
