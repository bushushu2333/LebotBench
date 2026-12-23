"""Temporary, offline, loopback-only handoff to a user's own assistant."""

from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import time
import webbrowser

import challenges
import views

BODY = """
<section class="panel">
<span class="kicker">AI 工作实测　/　手动发题</span>
<h1>给你常用的 AI 出道题</h1>
<p>复制一道题，发到新的 AI 会话里。把它的最终答案贴回来，这台电脑会按同样的规则验收。此页只在本机处理，使用外部 AI 可能消耗你的额度。</p>
<div class="two">
<label>你用的模型（选填）<input id="model" maxlength="90" placeholder="模型名称和推理档"></label>
<label>智能体工具（选填）<input id="harness" maxlength="90" placeholder="工具名称和版本"></label>
</div><label>选择一项工作<select id="pick">@@OPTIONS@@</select></label>
<pre id="prompt"></pre>
<div class="split"><button id="copy">复制题目并开始计时</button><small id="timer" role="status">等待发题</small></div>
</section>
<section class="panel">
<h2>这份修改能通过吗？</h2>
<p>只粘贴 AI 返回的 JSON。不要填写 API 密钥、账号或私人项目内容。</p>
<textarea id="answer" maxlength="4096" rows="5" placeholder="把最终答案粘贴到这里" aria-label="最终答案"></textarea>
<div class="split"><button id="check">在本机验收</button><b id="verdict" role="status"></b></div>
</section>
<section class="panel">
<div class="split"><h2>本次记录</h2><button class="secondary" id="save">保存记录</button></div>
<p>记录包含手动复制和粘贴的时间，仅供体验。每次验收都会留下结果，不保存回答原文。</p>
<div id="rows"></div></section>
<footer><span>离开 20 分钟后自动关闭服务，关闭后不再保留页面记录。</span><button id="stop" class="secondary">结束本次测试</button></footer>
"""
CSS = """
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
main{max-width:900px}label{display:block;font-size:14px;margin:16px 0 0;font-weight:600}
input,select,textarea{border-radius:10px;border:1px solid var(--line);padding:11px 12px;margin-top:6px;background:#fff;width:100%;color:inherit;font-weight:400}
textarea,pre{font:14px/1.66 ui-monospace,monospace}
pre{overflow:auto;max-height:300px;background:#f7f6f2;border-radius:12px;white-space:pre-wrap;overflow-wrap:anywhere;padding:14px}
textarea{resize:vertical;margin:16px 0}
button{border:none;border-radius:12px;background:#dc4610;color:white;font-weight:650;padding:11px 17px}
button.secondary{color:var(--ink);background:#f1eee8}button:disabled{opacity:.55}
#rows p{border-top:1px solid var(--line);padding-top:9px;overflow-wrap:anywhere}
@media(max-width:580px){.two{grid-template-columns:1fr;gap:0}}
"""
SCRIPT = """
'use strict';
const tasks=@@TASKS@@,byId=id=>document.getElementById(id);
const historyRows=[];
let start=null;
const label=()=>tasks[byId('pick').selectedIndex];
function reset(){
 start=null;
 byId('prompt').textContent=label().prompt;
 byId('answer').value='';
 byId('timer').textContent='等待发题';
 byId('verdict').textContent='';
}
function say(txt){byId('verdict').textContent=txt}
async function post(action,data){
 const r=await fetch('./'+action,{method:'POST',headers:{'Content-Type':'application/json','X-LebotBench':'studio'},body:JSON.stringify(data),credentials:'omit'});
 if(!r.ok)throw new Error('本机验收未完成');
 return r.json()
}
byId('pick').onchange=reset;
byId('copy').onclick=async()=>{
 try{
  await navigator.clipboard.writeText(label().prompt);
  byId('timer').textContent='已复制';
 }catch(e){
  const range=document.createRange();range.selectNodeContents(byId('prompt'));
  const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);
  byId('timer').textContent='请手动复制选中的文字';
 }
 if(start===null)start=performance.now()
};
setInterval(()=>{if(start!==null)byId('timer').textContent='计时中 · '+Math.floor((performance.now()-start)/1000)+' 秒'},2000);
byId('check').onclick=async()=>{
 const answer=byId('answer').value.trim();
 if(!answer)return say('先粘贴一份答案。');
 const item=label(),seconds=start===null?null:Math.round((performance.now()-start)/1000);
 byId('check').disabled=byId('pick').disabled=true;
 try{
  const r=await post('check',{id:item.id,answer});
  const row={id:item.id,task:item.title,model:byId('model').value,harness:byId('harness').value,seconds,...r};
  historyRows.push(row);
  const text=r.reason+' · '+r.checks+' / '+r.total+' 项通过';
  say(text);start=null;byId('timer').textContent=seconds===null?'未计时':'用时 '+seconds+' 秒';
  const p=document.createElement('p');p.textContent=[item.title,row.model,row.harness,text,byId('timer').textContent].filter(Boolean).join('　');byId('rows').prepend(p)
 }catch(e){say('连接已结束。请重新打开“测我的 AI”。')}
 finally{byId('check').disabled=byId('pick').disabled=false}
};
byId('save').onclick=()=>{
 if(!historyRows.length)return say('先完成一次验收。');
 const a=document.createElement('a');
 const url=URL.createObjectURL(new Blob([JSON.stringify({kind:'manual',tasks:historyRows},null,2)],{type:'application/json'}));
 a.href=url;a.download='LebotBench-manual.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
};
byId('stop').onclick=async()=>{
 try{await post('close',{})}finally{document.querySelector('main').textContent='本次体验已结束，可以关闭这个页面。'}
};reset();
"""


def page():
    tasks = challenges.catalog()
    opts = ''.join('<option>' + escape(t['id'] + ' · ' + t['title']) + '</option>' for t in tasks)
    data = json.dumps(tasks, ensure_ascii=False).replace('<', r'\u003c')
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>测我的 AI · LebotBench</title>'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><style>{views.THEME}{CSS}</style></head>'
        f'<body><main>{views.BRAND}'
        + BODY.replace('@@OPTIONS@@', opts)
        + '</main><script>'
        + SCRIPT.replace('@@TASKS@@', data)
        + '</script></body></html>'
    ).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def send(self, payload, typ):
        self.send_response(200)
        self.send_header('Content-Type', typ + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header(
            'Content-Security-Policy',
            "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get('Host') != self.server.host or self.path != self.server.prefix:
            return self.send_error(404)
        self.send(page(), 'text/html')

    def do_POST(self):
        s = self.server
        if (
            self.headers.get('Host') != s.host
            or self.headers.get('Origin') != 'http://' + s.host
            or self.headers.get('X-LebotBench') != 'studio'
            or self.headers.get('Content-Type') != 'application/json'
            or self.path not in [s.prefix + 'check', s.prefix + 'close']
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 24576:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if self.path.endswith('/close'):
                s.stop = True
                return self.send(b'{}', 'application/json')
            result = challenges.grade(data['id'], data['answer'])
        except (KeyError, TypeError, ValueError, RecursionError):
            return self.send_error(400)
        s.last = time.monotonic()
        self.send(json.dumps(result).encode(), 'application/json')


def server():
    s = HTTPServer(('127.0.0.1', 0), Handler)
    s.host = '127.0.0.1:' + str(s.server_port)
    s.prefix = '/' + secrets.token_urlsafe(24) + '/'
    s.timeout = 0.5
    s.stop = False
    s.last = time.monotonic()
    return s


def start(_dest=None, open_page=True, on_ready=None, cancel=None):
    with server() as s:
        url = 'http://' + s.host + s.prefix
        opened = False
        if open_page:
            try:
                opened = webbrowser.open(url, new=2)
            except Exception:
                pass
        if not opened:
            print('请在这台电脑上打开', url, flush=True)
        if on_ready:
            on_ready(url, opened)
        while not s.stop and time.monotonic() - s.last < 1200:
            if cancel and cancel.is_set():
                break
            s.handle_request()
