"""Offline, warm Chromium DOM workload for LebotBench. No user profile or driver."""
from __future__ import annotations

import http.server
import json
import math
import os
from pathlib import Path
import queue
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time


_PAGE = r"""<!doctype html><meta charset="utf-8"><title>LebotBench</title>
<style>body {margin:0;display:grid;grid-template-columns:1fr 1fr} iframe {width:490px;height:300px;border:0}</style>
<body><script>
'use strict';
const template = `<!doctype html><meta charset="utf-8">
<style>table{width:100%;border-collapse:collapse;font:13px sans-serif}
td{border-bottom:1px solid #eee;padding:2px} [hidden]{display:none}</style>
<input id="filter" type="search" aria-label="Search">
<form><input name="ticket"><input name="label"><button>Save</button></form>
<table><tbody></tbody></table>`;
function frame() {
  return new Promise(resolve => {
    const f = document.createElement('iframe');
    f.onload = () => resolve(f.contentDocument);
    f.srcdoc = template;
    document.body.append(f);
  });
}
function ticketPage(doc, lane) {
  const table = doc.querySelector('tbody'), form = doc.querySelector('form');
  const search = doc.querySelector('#filter');
  const row = (id, title) =>
    `<tr id="t${id}"><td>${id}</td><td>${title}</td><td><button>Delete</button></td></tr>`;
  table.innerHTML = Array.from({length:512}, (_,i) => row(i,'queue-'+(i%8))).join('');
  form.onsubmit = e => {
    e.preventDefault();
    const id = form.elements.ticket.value, title = form.elements.label.value;
    const tr = doc.getElementById('t'+id);
    if (tr) tr.cells[1].textContent = title;
    else table.insertAdjacentHTML('beforeend',row(id,title));
  };
  table.onclick = e => e.target.closest('tr').remove();
  search.oninput = () => {
    for (const tr of table.querySelectorAll('tr'))
      tr.hidden = !tr.cells[1].textContent.includes(search.value);
  };
  function save(id,label) {
    form.elements.ticket.value = id;
    form.elements.label.value = label;
    form.requestSubmit();
  }
  return step => {
    const q = (lane+step)%8, id = 8*step+q, extra = 512+step;
    const label = 'queue-'+q;
    save(extra,label+' new');
    save(id,label+' done');
    search.value = label;
    search.dispatchEvent(new doc.defaultView.Event('input',{bubbles:true}));
    const results = table.querySelectorAll('tr:not([hidden])');
    const updated = doc.getElementById('t'+id);
    if (results.length !== 65 || updated.hidden || updated.cells[1].textContent !== label+' done'
        || doc.getElementById('t'+extra).hidden || table.offsetHeight <= 0)
      throw new Error('filter, layout or edit verification failed');
    let sum = 0;
    for (const r of results) sum += Number(r.cells[0].textContent);
    doc.querySelector('#t'+extra+' button').click();
    if (table.rows.length !== 512 || doc.getElementById('t'+extra))
      throw new Error('delete verification failed');
    return sum;
  };
}
async function post(data) {
  const r = await fetch('./result',{method:'POST',body:JSON.stringify(data)});
  if (!r.ok) throw new Error('local result transport');
}
async function main() {
  let version = navigator.userAgent;
  try {
    const info = await navigator.userAgentData.getHighEntropyValues(['fullVersionList']);
    const brands = info.fullVersionList.filter(x=>/Chrome|Edge|Chromium/.test(x.brand));
    if (brands.length) version = brands.map(x=>x.brand+' '+x.version).join(' / ');
  } catch(e) {}
  await post({id:0,version});
  while (true) {
    const id = await (await fetch('./next',{cache:'no-store'})).json();
    if (id === -1) { window.close(); return; }
    if (id === 0) continue;
    try {
      document.querySelectorAll('iframe').forEach(f=>f.remove());
      const docs = await Promise.all(Array.from({length:4},frame));
      let sum = 0;
      const start = performance.now();
      const pages = docs.map(ticketPage);
      for (let step=0;step<40;step++) for (const run of pages) sum+=run(step);
      const ms = performance.now()-start;
      await post({id,ms,sum});
    } catch(e) { await post({id,error:String(e)}); }
  }
}
main().catch(e=>post({id:-1,error:String(e)}));
</script></body>""".encode()

_EXPECTED = sum(sum(range((lane + step) % 8, 512, 8)) + 512 + step
                for step in range(40) for lane in range(4))


def _browser() -> str:
    if sys.platform == 'darwin':
        paths = [root + '/' + app + '.app/Contents/MacOS/' + app
                 for root in ('/Applications', str(Path.home() / 'Applications'))
                 for app in ('Google Chrome', 'Microsoft Edge', 'Chromium')]
    elif os.name == 'nt':
        paths = [str(Path(os.environ[root]) / name)
                 for name in ('Google/Chrome/Application/chrome.exe',
                              'Microsoft/Edge/Application/msedge.exe')
                 for root in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')
                 if os.environ.get(root)]
    else:
        paths = []
    paths.extend(shutil.which(n) for n in ('google-chrome', 'google-chrome-stable',
                 'chromium', 'chromium-browser', 'microsoft-edge', 'msedge', 'chrome'))
    for path in paths:
        if path and Path(path).is_file():
            return path
    raise FileNotFoundError('No Chrome, Chromium or Microsoft Edge found')


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, kind='application/json'):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; connect-src 'self'; frame-src 'self'; "
                         "style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        s = self.server
        if self.path == s.prefix:
            self.reply(_PAGE, 'text/html; charset=utf-8')
        elif self.path == s.prefix + 'next':
            try:
                cmd = s.jobs.get(timeout=15)
            except queue.Empty:
                cmd = 0
            self.reply(str(cmd).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        s = self.server
        size = int(self.headers.get('Content-Length', '0'))
        if (self.path != s.prefix + 'result' or not 0 < size <= 4096
                or self.headers.get('Origin') != s.origin):
            self.send_error(403)
            return
        message = json.loads(self.rfile.read(size))
        self.reply(b'{}')
        s.results.put(message)


class BrowserBench:
    """Use as a context manager. run() returns verified DOM work in milliseconds."""

    def __enter__(self):
        path = _browser()
        self._seq = 0
        self._proc = self._srv = self._thread = None
        self._folder = tempfile.TemporaryDirectory(prefix='lebot-browser-')
        try:
            s = self._srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
            s.prefix = '/' + secrets.token_hex(16) + '/'
            s.origin = 'http://127.0.0.1:' + str(s.server_port)
            s.jobs, s.results = queue.Queue(), queue.Queue()
            self._thread = threading.Thread(target=s.serve_forever, args=(0.1,), daemon=True)
            self._thread.start()
            args = [path, '--headless=new', '--window-size=1060,720', '--disable-gpu',
                    '--user-data-dir=' + self._folder.name, '--disable-extensions',
                    '--disable-background-networking', '--disable-sync', '--disable-default-apps',
                    '--disable-component-update', '--no-first-run', '--no-default-browser-check',
                    '--disable-search-engine-choice-screen', '--password-store=basic',
                    '--use-mock-keychain', '--no-proxy-server', '--disable-background-timer-throttling',
                    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                    '--metrics-recording-only', s.origin + s.prefix]
            self._proc = subprocess.Popen(args, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.version = self._receive(0)['version']
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def _receive(self, seq):
        until = time.monotonic() + 90
        while time.monotonic() < until:
            try:
                reply = self._srv.results.get(timeout=0.5)
            except queue.Empty:
                if self._proc.poll() is not None:
                    raise RuntimeError('Headless browser exited with code %s' % self._proc.returncode)
                continue
            if 'error' in reply or reply.get('id') != seq:
                raise RuntimeError('Browser verification: %s' % reply)
            return reply
        raise TimeoutError('Headless browser timed out waiting for result %d' % seq)

    def run(self) -> float:
        self._seq += 1
        self._srv.jobs.put(self._seq)
        result = self._receive(self._seq)
        ms = float(result['ms'])
        if not math.isfinite(ms) or ms <= 0 or result['sum'] != _EXPECTED:
            raise ValueError('Incorrect browser checksum or time')
        return ms

    def __exit__(self, *args):
        if self._proc:
            self._srv.jobs.put(-1)
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=5)
        if self._srv:
            if self._thread and self._thread.is_alive():
                self._srv.shutdown()
                self._thread.join(timeout=2)
            self._srv.server_close()
        # Windows may briefly retain handles while renderer children wind down.
        for attempt in range(10):
            try:
                self._folder.cleanup()
                break
            except OSError:
                if attempt == 9:
                    raise
                time.sleep(0.25)


if __name__ == '__main__':
    with BrowserBench() as bench:
        print(bench.version)
        print('warmup (ms)', bench.run())
        print('samples (ms)', [bench.run() for _ in range(3)])
