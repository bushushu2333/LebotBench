"""Optional desktop fallback for a single CLI session. Reuse the verified DOM workload."""
from contextlib import ExitStack, contextmanager
from http.server import ThreadingHTTPServer
import os
import queue
import secrets
import sys
import threading
import webbrowser

import browserbench

TIMEOUT = 90
_BANNER = """<body>
<style>
body{background:#faf8f3;color:#29251f;font:16px/1.6 system-ui,sans-serif;gap:12px;
     padding:24px;max-width:1000px;margin:auto}header{grid-column:1/-1}
strong{font-size:22px;color:#b43b11}p{margin:6px 0}
iframe{background:white;border-radius:12px;pointer-events:none}
</style>
<header><strong>LebotBench · 本机浏览器测试</strong>
<p id="status">正在自动处理下方的模拟工单。请保持此页打开，暂时不要操作表单。</p>
<p>测试只在本机进行。完成后可以关闭此页，详细报告将另行打开。</p></header>"""
# Change only the surrounding page and end-of-session messages. In particular,
# do not close or navigate a user's existing browser tab on completion.
_DONE = """if (id < 0) {
  document.querySelectorAll('iframe').forEach(f=>f.remove());
  document.getElementById('status').textContent = id === -1 ?
    '浏览器测试已完成，可以关闭此页。' : '测试已中止，请查看程序提示。';
  return;
}"""
_PAGE = (browserbench._PAGE.decode()
         .replace('<body>', _BANNER, 1)
         .replace('if (id === -1) { window.close(); return; }', _DONE)
         .replace('main().catch(e=>post({id:-1,error:String(e)}));', """main().catch(e=>{
           document.getElementById('status').textContent = '本机测试连接已结束，请查看程序提示。';
           post({id:-1,error:String(e)}).catch(()=>{});
         });""").encode())


class _Handler(browserbench._Handler):
    timeout = 10

    def end_headers(self):
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'SAMEORIGIN')
        super().end_headers()

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.headers.get('Host') != self.server.origin[7:]:
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        if self.path == self.server.prefix:
            self.reply(_PAGE, 'text/html; charset=utf-8')
        else:
            super().do_GET()

    def reply(self, data, kind='application/json'):
        super().reply(data, kind)
        if data in (b'-1', b'-2'):
            self.server.finished.set()


class _Window(browserbench.BrowserBench):
    """Use the original run() for sequence, timing and independent checksum checks."""

    def _receive(self, seq):
        try:
            msg = self._srv.results.get(timeout=TIMEOUT)
        except queue.Empty:
            raise TimeoutError('等待本机浏览器超时，请保持测试页打开。') from None
        if (not isinstance(msg, dict) or 'error' in msg or type(msg.get('id')) is not int
                or msg['id'] != seq):
            raise RuntimeError('系统浏览器未能打开测试页，或返回的测试结果无效。')
        if seq and (type(msg.get('ms')) not in (int, float) or type(msg.get('sum')) is not int):
            raise ValueError('浏览器计时或校验值无效。')
        return msg

    def __enter__(self):
        self._seq = 0
        s = self._srv = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        s.origin = 'http://127.0.0.1:' + str(s.server_port)
        s.prefix = '/' + secrets.token_hex(24) + '/'
        s.jobs, s.results, s.finished = queue.Queue(), queue.Queue(), threading.Event()

        def launch():
            try:
                if webbrowser.open(s.origin + s.prefix, new=2):
                    return
            except Exception:
                pass
            s.results.put({'error': 'open'})

        self._thread = threading.Thread(target=s.serve_forever, args=(0.1,), daemon=True)
        self._thread.start()
        try:
            threading.Thread(target=launch, daemon=True).start()
            version = self._receive(0).get('version')
            if not isinstance(version, str) or not version.strip():
                raise ValueError('无法识别系统浏览器。')
            self.version = 'System browser · ' + version
            return self
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise

    def __exit__(self, exc_type, *args):
        s = self._srv
        s.jobs.put(-1 if exc_type is None else -2)
        if hasattr(self, 'version'):
            s.finished.wait(1)
        s.shutdown()
        self._thread.join(timeout=2)
        s.server_close()


def _desktop():
    if os.environ.get('SSH_CONNECTION') and not os.environ.get('DISPLAY'):
        return False
    return bool(os.name == 'nt' or sys.platform == 'darwin' or
                os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))


@contextmanager
def support(allow_window=True):
    """Scope the preflight and engine choice to one main.main() invocation."""
    if not allow_window or not _desktop():
        yield
        return
    lookup, native = browserbench._browser, browserbench.BrowserBench
    try:
        executable = lookup()
    except FileNotFoundError:
        executable = None

    @contextmanager
    def select():
        with ExitStack() as stack:
            engine = None
            if executable:
                try:
                    engine = stack.enter_context(native())
                except (OSError, RuntimeError, ValueError, KeyError):
                    pass
            if engine is None:
                engine = stack.enter_context(_Window())
            # A failed measurement must invalidate the run, never switch engines.
            yield engine

    try:
        browserbench._browser = lambda: executable  # Permit the CLI preflight on Safari / Firefox.
        browserbench.BrowserBench = select
        yield
    finally:
        browserbench._browser, browserbench.BrowserBench = lookup, native
