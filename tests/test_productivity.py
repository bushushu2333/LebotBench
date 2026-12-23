import contextlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import agent_io
import challenges
import main
import productivity as ai
import studio
from tests.test_challenges import SOLUTIONS


class FakeModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.seen.append((self.path, self.headers.get('Authorization'), len(msg['messages'])))
        if msg['model'] == 'limited':
            self.send_response(429)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream' if msg['stream'] else 'application/json')
        self.end_headers()
        text = SOLUTIONS['code-01']
        if msg['stream']:
            obj = dict(model='<img onerror=bad>', choices=[dict(delta=dict(content=text))])
            self.wfile.write(b'data: ' + json.dumps(obj).encode() + b'\n\ndata: [DONE]\n\n')
        else:
            obj = dict(model='example', choices=[dict(message=dict(content=text))])
            self.wfile.write(json.dumps(obj).encode())


class Tests(unittest.TestCase):
    def test_order_and_coverage(self):
        ids = {t['id'] for t in challenges.catalog()}
        for k in ai.LEVELS:
            for n in range(3):
                lanes = ai.schedule('full', k, n)
                self.assertEqual(len(lanes), k)
                self.assertEqual(sorted(t['id'] for group in lanes for t in group), sorted(ids))

    def test_full_plan_cost_and_recommendation(self):
        cfg = ai.Settings('mock', url='http://127.0.0.1:8000/v1', scale='full', levels=ai.LEVELS)

        def invoke(c, t):
            return dict(answer=SOLUTIONS[t['id']])

        doc = ai.run(cfg, invoke=invoke)
        self.assertEqual(doc['manifest']['total'], 288)
        for out in doc['outcomes']:
            s = out['summary']
            self.assertEqual(s['stable_pct'], 100)
            self.assertEqual(s['passed'], 72)
            self.assertIsNone(s['per_success'])
            self.assertNotIn('answer', out['runs'][0][0][0])
        self.assertEqual(ai.paired(doc, doc, 4), (0, (0, 0)))
        doc['outcomes'][0]['runs'][0][0].pop()
        with self.assertRaises(ValueError):
            ai.paired(doc, doc, 1)

    def test_timing(self):
        cfg = ai.Settings('mock', url='http://127.0.0.1:8000', scale='trial', levels=(2,), timeout=10)
        doc = ai.run(cfg, invoke=lambda c, t: dict(answer=SOLUTIONS[t['id']]))
        batches = doc['outcomes'][0]['runs']
        for run in batches:
            for lane in run:
                for n, row in enumerate(lane):
                    row.update(offset=n, seconds=1, cost_usd=1)
            run[1][-1].update(passed=False, reason='失败')
        s = ai.summarize(batches, 2, 'trial', 10)
        self.assertEqual(s['batches'][0], dict(real_s=4, scored_s=13, ok=7))
        self.assertEqual(s['points'], 87.5)
        self.assertAlmostEqual(s['per_success'], 16 / 14)
        self.assertAlmostEqual(s['scored_per_hour'], 3600 * 14 / 26)
        self.assertIsNone(ai.recommend([s]))

    def test_unknown_budget_rejects(self):
        with self.assertRaises(ValueError):
            ai.Settings('m', url='https://example.org/v1', max_usd=1).check()
        c = ai.Settings('mock', harness='fake', adapter=__file__, max_usd=1)
        for reply in [
            dict(cost_usd=0.5),
            dict(cost_usd=2, budget_enforced=True),
            dict(budget_enforced=True),
        ]:
            doc = ai.run(c, invoke=lambda c, t: dict(reply, answer=SOLUTIONS[t['id']]))
            self.assertEqual(doc['outcomes'][0]['summary']['passed'], 0)

    def test_explicit_count(self):
        for command in [['--local-model'], ['--ai'], ['--ai', '--suite', 'full', '--confirm-calls', '1']]:
            with (
                self.assertRaises(SystemExit),
                contextlib.redirect_stderr(StringIO()),
                contextlib.redirect_stdout(StringIO()),
                patch('productivity.run') as run,
            ):
                main.main(argv=command + ['--model', 'm', '--endpoint', 'http://127.0.0.1:8080/v1'])
            run.assert_not_called()

    def test_harness_and_sse(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), FakeModel) as s, tempfile.TemporaryDirectory() as out:
            s.seen = []
            threading.Thread(target=s.serve_forever, daemon=True).start()
            url = f'http://127.0.0.1:{s.server_port}/v1'
            try:
                for name, stream, strategy, n in [
                    ('limited', True, 'single', 0),
                    ('model', True, 'review', 1),
                    ('model', False, 'single', 1),
                ]:
                    cfg = ai.Settings(
                        name, url=url, strategy=strategy, stream=stream, token='fixture-only'
                    )
                    with contextlib.redirect_stdout(StringIO()):
                        report = main.agent_run(cfg, Path(out), None)
                    data = main.record(report.with_name('result.json'))
                    main.check(data)
                    summary = data['outcomes'][0]['summary']
                    self.assertEqual(summary['passed'], n)
                    self.assertEqual(summary['limited'], 1 - n)
                    self.assertEqual(summary['first_ms'] is not None, stream and n == 1)
                    self.assertNotIn('fixture-only', str(data))
                    self.assertNotIn('<img onerror', report.read_text(encoding='utf8'))
                self.assertEqual([x[2] for x in s.seen], [1, 1, 3, 1])
                self.assertTrue(
                    all(x[:2] == ('/v1/chat/completions', 'Bearer fixture-only') for x in s.seen)
                )
            finally:
                s.shutdown()

    def test_manual(self):
        with studio.server() as s:
            thread = threading.Thread(target=s.serve_forever, daemon=True)
            thread.start()

            def fetch(path, origin):
                conn = http.client.HTTPConnection('127.0.0.1', s.server_port, timeout=3)
                try:
                    body = json.dumps(dict(id='code-01', answer=SOLUTIONS['code-01']))
                    conn.request(
                        'POST',
                        path,
                        body,
                        {'Origin': origin, 'X-LebotBench': 'studio', 'Content-Type': 'application/json'},
                    )
                    r = conn.getresponse()
                    return r.status, r.read()
                finally:
                    conn.close()

            try:
                origin = 'http://' + s.host
                self.assertEqual(fetch('/check', origin)[0], 403)
                self.assertEqual(fetch(s.prefix + 'check', 'https://wrong.invalid')[0], 403)
                self.assertTrue(json.loads(fetch(s.prefix + 'check', origin)[1])['passed'])
                self.assertIn('game-08', studio.page().decode())
            finally:
                s.shutdown()

    def test_reference(self):
        base = main.record(main.ROOT / 'reference-quick.json')
        self.assertTrue(base['provisional'])
        self.assertEqual(len(base['sessions']), 3)
        for item in base['sessions']:
            self.assertGreater(main.summarize(item['replay'])['score'], 0)

    def test_endpoints(self):
        for value in ['http://example.com', 'https://user@localhost/v1', 'https://example.com?key=foo']:
            with self.assertRaises(ValueError):
                agent_io.endpoint(value)
