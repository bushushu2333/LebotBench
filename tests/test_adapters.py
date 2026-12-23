"""Only isolated fake CLIs. No credentials, network, or installed tools used."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    import adapter_claude
    import adapter_codex
    import adapter_common
    import challenges
    import productivity
finally:
    sys.path.pop(0)


_TASK = challenges.catalog()[0]
_INPUT = dict(id=_TASK['id'], prompt=_TASK['prompt'], timeout=5, model='test-1', max_usd=None)
_ANSWER = json.dumps(dict(start='max(0,min(skip,total))',
                          stop='min(total,max(0,skip)+max(1,min(take,100)))',
                          more='max(0,skip)+max(1,min(take,100))<total'))

_FAKE = '''#!/usr/bin/env python3
import json, os, sys, time, subprocess
from pathlib import Path
d=Path(os.environ['FIXTURE'])
args=sys.argv[1:]
args_log={'argv':args, 'input':sys.stdin.buffer.read().decode(), 'inherited':'LEBOTBENCH_API_KEY' in os.environ}
(d/'received').write_text(json.dumps(args_log))
print('placeholder-private-data',file=sys.stderr)
mode=args[args.index('--model')+1]
if mode=='exit':sys.exit(3)
if mode=='sleep':
    worker=subprocess.Popen([sys.executable,'-c','import time;time.sleep(6)'])
    (d/'pid').write_text(str(worker.pid))
    time.sleep(6)
answer='placeholder-private-data' if mode=='bad' else os.environ['ANSWER']
if '--output-last-message' in args:
    print('placeholder-private-data')
    Path(args[args.index('--output-last-message')+1]).write_text(answer)
else:
    print(json.dumps({'type':'result','subtype':'success','is_error':mode=='error',
                      'result':answer,'total_cost_usd':42,'extra':'placeholder-private-data'}))
'''


class AdapterFlags(unittest.TestCase):
    def test_no_untrusted_args(self):
        adapter_common._validate(_INPUT)
        for changed in [{'model':'--unwanted-flag'}, {'model':'two words'}, {'timeout':False},
                        {'timeout':0}, {'prompt':'other'}, {'id':'web-03'}, {'max_usd':5},
                        {'other':'value'}]:
            with self.assertRaises(ValueError):
                adapter_common._validate({**_INPUT, **changed})

    def test_codex_isolation(self):
        flags = adapter_codex.command('test-1', Path('answer'))
        self.assertEqual(flags[-1], '-')
        self.assertEqual(flags[flags.index('--sandbox')+1], 'read-only')
        self.assertIn('--ignore-user-config', flags)
        self.assertIn('--ephemeral', flags)
        self.assertIn('web_search="disabled"', flags)
        disabled = {flags[i+1] for i, arg in enumerate(flags) if arg == '--disable'}
        self.assertTrue({'shell_tool', 'hooks', 'browser_use', 'multi_agent'} <= disabled)
        self.assertFalse(any('bypass' in f or 'approve' in f for f in flags))

    def test_claude_isolation(self):
        flags = adapter_claude.command('test-1', None)
        self.assertEqual(flags[flags.index('--tools')+1], '')
        self.assertEqual(flags[flags.index('--permission-prompts')+1], 'none')
        self.assertTrue({'--restricted', '--no-session-persistence', '--strict-mcp-config',
                         '--disable-slash-commands', '--print'} <= set(flags))
        self.assertFalse(any('bypass' in f or 'dangerous' in f for f in flags))


@unittest.skipIf(os.name == 'nt', 'Test executables use Unix shebangs')
class FakeCliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='cli qa ')
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.work = self.base / 'working directory'
        self.work.mkdir()
        (self.base / 'python3').symlink_to(sys.executable)
        for name in ('codex', 'claude'):
            f = self.base / name
            f.write_text(_FAKE)
            f.chmod(0o700)
        self.env = {'PATH': str(self.base), 'ANSWER': _ANSWER, 'FIXTURE': str(self.base),
                    'LEBOTBENCH_API_KEY': 'placeholder-private-data'}

    def ask(self, cli, **overrides):
        cmd = [sys.executable, '-I', '-B', str(ROOT / f'adapter_{cli}.py')]
        proc = subprocess.run(cmd, input=json.dumps({**_INPUT, **overrides}).encode(), env=self.env,
                              cwd=self.work, capture_output=True, timeout=10, check=True)
        self.assertNotIn(b'placeholder-private-data', proc.stdout)
        self.assertFalse(proc.stderr)
        self.assertEqual(list(self.work.iterdir()), [])
        return json.loads(proc.stdout)

    def test_both_transports(self):
        for cli in ('claude', 'codex'):
            result = self.ask(cli)
            self.assertEqual(result, {'answer': _ANSWER})
            self.assertTrue(challenges.grade(_TASK['id'], result['answer'])['passed'])
            check = json.loads((self.base / 'received').read_text())
            self.assertEqual(check['input'], _INPUT['prompt'])
            self.assertNotIn(_INPUT['prompt'], check['argv'])
            self.assertFalse(check['inherited'])

    def test_fail_closed(self):
        self.assertIn('error', self.ask('codex', max_usd=1))
        self.assertFalse((self.base / 'received').exists())
        self.assertIn('error', self.ask('claude', model='error'))
        self.assertIn('error', self.ask('codex', model='exit'))
        self.assertEqual(self.ask('claude', model='bad'), {'answer': '{}'})

    def test_parent_timeout_stops_process_tree(self):
        cfg = productivity.Settings(model='sleep', adapter=str(ROOT/'adapter_codex.py'),
                                    harness='fixture', timeout=1)
        with patch.dict(os.environ, self.env, clear=True):
            row = productivity.attempt(cfg, _TASK)
        self.assertEqual(row['reason'], '超时')
        self.assert_gone()

    def test_standalone_timeout_stops_process_tree(self):
        self.assertIn('error', self.ask('claude', model='sleep', timeout=1))
        self.assert_gone()

    def assert_gone(self):
        pid = int((self.base / 'pid').read_text())
        for _ in range(40):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            # A defunct process cannot run. Linux PID 1 in containers may not reap immediately.
            stat = Path(f'/proc/{pid}/stat')
            if stat.exists() and stat.read_text().split(') ')[1].startswith('Z'):
                return
            time.sleep(.025)
        self.fail('CLI descendant remained alive after timeout')


if __name__ == '__main__':
    unittest.main()
