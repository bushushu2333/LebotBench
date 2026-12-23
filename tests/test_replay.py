"""Offline invariants of the local replay. Does not start a timed benchmark."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import main
    import replay
    from replay_work import Project, CHECKS
finally:
    sys.path.pop(0)


def record(mode='quick', solo=300, four=500, pace=8):
    n, length, _, _ = replay.MODES[mode]

    def batch():
        return {key: dict(solo_ms=solo, four_ms=four) for key in replay.SCENES}

    raw = dict(mode=mode, fingerprint=replay.fingerprint(), rule=replay.RULE,
               python='3.12.10', warmup=batch(), rounds=[batch() for _ in range(n)],
               duration_s=length, bins={key: [pace] * length for key in replay.SCENES},
               elapsed_s=length + 1)
    raw['metrics'] = replay._metrics(raw)
    return raw


class ReplayTests(unittest.TestCase):
    def test_report_labels_keep_existing_scores_compatible(self):
        self.assertEqual(replay.LABELS, dict(code='改代码', web='做网页', game='模拟闯关', io='整理文件'))
        raw = record()
        doc = dict(kind='hardware', replay=raw, summary=main.summarize(raw))
        for version in ('2.0.0', main.APP_VERSION):
            main.check(dict(doc, app_version=version))
        with self.assertRaises(ValueError):
            main.check(dict(doc, app_version='9.9.9'))
        with self.assertRaises(ValueError):
            main.check(dict(doc, app_version='2.0.0', summary=dict(doc['summary'], score=0)))

    def test_workflow_checks_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = Project(root)
            (root / 'package_000.txt').unlink()
            for name in replay.SCENES:
                self.assertEqual(getattr(project, name)(), CHECKS[name])
            (root / 'package_001.txt').write_bytes(b'x')
            with self.assertRaises(ValueError):
                project.io()
            (root / 'zone_00.py').write_bytes(b'x')
            with self.assertRaises(ValueError):
                project.code()
            project.products.write_bytes(b'[]')
            with self.assertRaises(ValueError):
                project.web()
            with patch('replay_work.GAME_CRC', 0):
                with self.assertRaises(ValueError):
                    project.game()

    def test_scoring_and_reference(self):
        reference = replay.reference([record(solo=320), record(), record(solo=250)])
        self.assertEqual(replay.score(record(), reference)['score'], 1_000_000)
        data = record(solo=250, four=400, pace=12)
        actual = replay.score(json.loads(json.dumps(data)), reference)
        for a, b in zip(actual['ratios'], (1.2, 1.25, 1.5)):
            self.assertAlmostEqual(a, b)
        expected = round(1e6 * 1.2**.4 * 1.25**.35 * 1.5**.25)
        self.assertEqual(actual['score'], expected)
        data['rounds'][0]['code']['solo_ms'] = 950
        data['warmup']['web']['four_ms'] = 2500
        self.assertEqual(replay.score(data, reference), actual)

    def test_four_scenes_have_equal_weights_and_are_mandatory(self):
        reference = replay.reference([record() for _ in range(3)])
        data = record()
        for row in data['rounds']:
            row['code']['solo_ms'] /= 2
        data['metrics'] = replay._metrics(data)
        self.assertEqual(replay.score(data, reference)['score'], round(1e6 * 2**.1))
        del data['bins']['io']
        with self.assertRaises(ValueError):
            replay.score(data, reference)

    def test_sustained_intervals(self):
        data = record('standard')
        data['bins']['game'] = [12]*60 + [8]*300 + [30]*240 + [6]*300
        data['metrics'] = replay._metrics(data)
        replay.validate(data)
        scene = data['metrics']['game']
        self.assertEqual(scene['early_tps'], 8)
        self.assertEqual(scene['sustained_tps'], 6)
        self.assertEqual(scene['retention_pct'], 75)

    def test_protocol_boundaries(self):
        q, s = record(), record('standard')
        ref = replay.reference([q, q, q])
        for rows in ([q, s, s], [q, q], [record('smoke')]*3):
            with self.assertRaises(ValueError):
                replay.reference(rows)
        for row in (s, dict(q, python='3.12.8'), dict(q, fingerprint='outdated'),
                    dict(q, rule='older'), dict(q, rounds=[]), dict(q, elapsed_s=0)):
            with self.assertRaises(ValueError):
                replay.score(row, ref)
        for ref_bad in (dict(ref, n=1), dict(ref, metrics={})):
            with self.assertRaises(ValueError):
                replay.score(q, ref_bad)

    def test_data_integrity(self):
        for damage in [
            lambda d: d['bins']['code'].pop(),
            lambda d: d['bins']['game'].__setitem__(2, False),
            lambda d: d['metrics']['game'].update(early_tps=1),
            lambda d: d['rounds'][0]['web'].update(four_ms=float('nan')),
            lambda d: d['bins'].update(io=[0] * 15),
        ]:
            data = record()
            damage(data)
            with self.assertRaises(ValueError):
                replay.validate(data)

    def test_cancellation_prevents_spawn(self):
        flag = threading.Event()
        flag.set()
        for stop in (flag, flag.is_set):
            with self.assertRaises(InterruptedError):
                replay.run('smoke', cancel=stop)


if __name__ == '__main__':
    unittest.main()
