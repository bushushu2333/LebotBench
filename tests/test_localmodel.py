"""Only simulated responses. Never probe a model or network endpoint in tests."""
import json
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import localmodel as lm
finally:
    sys.path.pop(0)

URL = 'http://localhost:8080/v1'
NAME = 'test/model:7b'


def fake_call(_url, model, messages, *, timeout, stream, limit, key):
    assert _url.startswith('http://127.0.0.1:8080/')
    assert key == ''
    assert stream and limit == 128 and timeout == 45
    return dict(answer=lm.OUTPUT, telemetry=dict(
        actual_model=model, input_bytes=len(messages[0]['content'].encode()),
        status=200, output_chars=len(lm.OUTPUT), first_ms=25.0, total_ms=500.0,
        input_tokens=100, output_tokens=48))


class LocalModelTest(unittest.TestCase):
    def test_stream_without_network_and_no_auth_header(self):
        events = [
            {'model': NAME, 'choices': [{'delta': {'content': lm.OUTPUT}}]},
            {'choices': [], 'usage': {'completion_tokens': 60}},
        ]
        payload = b''.join(b'data: ' + json.dumps(x).encode() + b'\n\n' for x in events)
        with patch.object(lm.agent_io.http.client, 'HTTPConnection') as connect:
            request = connect.return_value
            response = request.getresponse.return_value
            response.status = 200
            response.getheader.return_value = 'text/event-stream'
            response.readline.side_effect = io.BytesIO(payload + b'data: [DONE]\n\n').readline
            item = lm._probe(URL, NAME, 0)
            self.assertIsNotNone(item['first_ms'])
            self.assertEqual(item['output_tokens'], 60)
            self.assertEqual(item['actual_model'], NAME)
            self.assertNotIn('Authorization', request.request.call_args.kwargs['headers'])
            self.assertEqual(request.request.call_args.args[1], '/v1/chat/completions')
            connect.assert_called_once_with('127.0.0.1', 8080, timeout=45)

    def test_loopback_only_before_any_request(self):
        with patch.object(lm, '_request') as probe:
            for url in ('https://127.0.0.1', 'http://localhost.other', 'http://example.test',
                        'http://127.0.0.1@remote.test', 'http://127.0.0.1:0',
                        'http://localhost:65536', 'http://localhost?key=value',
                        'http://localhost/#x', 'http://[::ffff:127.0.0.1]',
                        'http://localhost/admin', 'http://127.0.0.1\r\n'):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    lm.run(url, NAME)
            for model in ('', 'sk-test', 'https://somewhere.test/m', '/Users/private', 'x\nkey'):
                with self.subTest(model=model), self.assertRaises(ValueError):
                    lm.run(URL, model)
            probe.assert_not_called()
        self.assertEqual(lm._url('http://localhost:1234'), 'http://127.0.0.1:1234/v1')
        self.assertEqual(lm._url('http://[::1]:8000/v1/'), 'http://[::1]:8000/v1')
        self.assertEqual(lm._url('http://127.0.0.1/chat/completions/'),
                         'http://127.0.0.1/chat/completions')

    def test_exact_input_schedule_metrics_and_no_output_log(self):
        calls = []
        with patch.object(lm, '_request', lm._probe), patch.object(lm.agent_io, 'call', fake_call):
            data = lm.run(URL, NAME, lambda pct, _msg: calls.append(pct))
        self.assertEqual(calls, [i / 20 for i in range(21)])
        self.assertEqual([g['lanes'] for g in data['groups']], [1, 4])
        for g in data['groups']:
            self.assertEqual([r['kind'] for r in g['rows']], ['short', 'long'] * 5)
            self.assertEqual(g['summary']['matched'], 10)
            self.assertEqual(g['summary']['first_ms'], 25)
            self.assertEqual(g['summary']['tokens_s'], 96)
            self.assertEqual(g['summary']['chars_s'], 2 * len(lm.OUTPUT))
            self.assertGreater(g['rows'][1]['input_bytes'], g['rows'][0]['input_bytes'])
            self.assertEqual(g['by_input']['long']['matched'], 5)
        self.assertNotIn(lm.OUTPUT, json.dumps(data))
        self.assertNotIn(URL, json.dumps(data))
        self.assertIn('本机模型', lm.render(data))

    def test_missing_stream_or_usage_does_not_imply_zero_speed(self):
        with patch.object(lm.agent_io, 'call', return_value={
                'answer': lm.OUTPUT,
                'telemetry': {'output_chars': len(lm.OUTPUT), 'total_ms': 1500}}):
            sample = lm._probe(URL, NAME, 0)
        summary = lm._summary([sample])
        self.assertIsNone(summary['first_ms'])
        self.assertIsNone(summary['tokens_s'])
        self.assertGreater(summary['chars_s'], 0)
        self.assertEqual(summary['first_count'], 0)

    def test_rejected_text_and_error_count(self):
        with patch.object(lm.agent_io, 'call', return_value={
                'answer': 'Something else', 'telemetry': {'total_ms': 10}}):
            item = lm._probe(URL, NAME, 2)
        self.assertIn('不符', item['error'])
        self.assertEqual(lm._failure(429, 'HTTP 429'), '服务限流')
        self.assertEqual(lm._failure(404, 'HTTP 404'), '未找到接口或模型')
        self.assertEqual(lm._failure(None, '服务超时'), '请求超时')
        with patch.object(lm, '_request', return_value={'error': '服务限流'}):
            data = lm.run(URL, NAME)
        self.assertIsNone(data['groups'][0]['effective_chars_s'])
        self.assertEqual(data['groups'][0]['summary']['errors']['服务限流'], 10)
        data.update(model='<b>unsafe</b>', observed_models=['</p><script>bad</script>'])
        html = lm.render(data)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;b&gt;unsafe&lt;/b&gt;', html)

    def test_hard_timeout_and_no_key(self):
        with patch.dict(os.environ, {'LEBOTBENCH_API_KEY': 'fake-value'}), patch.object(
                lm.subprocess, 'run', side_effect=subprocess.TimeoutExpired('test', 48)) as proc:
            self.assertEqual(lm._request(URL, NAME, 0), {'error': '请求超时'})
            self.assertNotIn('LEBOTBENCH_API_KEY', proc.call_args.kwargs['env'])
            self.assertEqual(proc.call_args.kwargs['timeout'], 48)


if __name__ == '__main__':
    unittest.main()
