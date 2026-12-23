"""Explicit local endpoint timing. No service discovery, stored credentials or uploads."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from html import escape
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_io

PROTOCOL = '2.0-local-model.1'
LIMIT = 128
TIMEOUT = 45
PER_LANE = 10
REQUESTS = PER_LANE * 2
OUTPUT = ('The lamp is green. Build the small project, run every unit test, check the results, '
          'and save the final report in the project folder. Repeat this process after each change.')
CONTEXT = ''.join(f'Project {n:03}: staged files {n * 9}, tests {n * 7}, status ready.\n'
                  for n in range(96))
_ENDPOINT = re.compile(
    r'http://(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?'
    r'(/(?:v1(?:/chat/completions)?|chat/completions)?/?)?', re.I | re.ASCII)


def _url(value):
    match = _ENDPOINT.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError('本地模型只允许 HTTP 回环地址，例如 http://127.0.0.1:8080/v1。')
    host, port, path = match.groups()
    if port and not 1 <= int(port) <= 65535:
        raise ValueError('本机服务端口无效。')
    # Pin localhost to the numeric loopback. Avoid DNS and system proxy lookup.
    host = '[::1]' if host == '[::1]' else '127.0.0.1'
    path = (path or '').rstrip('/') or '/v1'
    return 'http://' + host + ((':' + str(int(port))) if port else '') + path


def _model(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w.][\w .+@:/-]{0,139}', value):
        raise ValueError('请输入模型标识，请勿粘贴密钥、地址或文件路径。')
    if (value.lower().startswith(('sk-', 'bearer ', 'ghp_', 'github_pat_', '../'))
            or '://' in value or '/..' in value or ':/' in value or value.strip() != value):
        raise ValueError('模型标识不能含密钥、地址或文件路径。')
    return value


def _prompt(index):
    text = CONTEXT if index % 2 else ''
    return (f'Case {index:02d}. Copy only the final line exactly. Do not add any comments.\n'
            + text + OUTPUT)


def _failure(status, error):
    if status == 429:
        return '服务限流'
    if status in (401, 403):
        return '服务要求授权或拒绝访问'
    if status in (408, 504) or error == '服务超时':
        return '请求超时'
    if status == 404:
        return '未找到接口或模型'
    if type(status) is int and status >= 300:
        return 'HTTP ' + str(status)
    if error == '连接失败':
        return '无法连接或连接中断'
    return '回复为空或格式异常'


def _probe(url, model, index):
    # Enforce the loopback-only policy even when invoked as a worker.
    result = agent_io.call(_url(url), _model(model), [{'role': 'user', 'content': _prompt(index)}],
                           timeout=TIMEOUT, stream=True, limit=LIMIT, key='')
    telemetry = result['telemetry']
    record = {key: telemetry.get(key) for key in (
        'connect_ms', 'headers_ms', 'first_ms', 'total_ms', 'status', 'input_bytes',
        'output_chars', 'input_tokens', 'output_tokens')}
    try:
        record['actual_model'] = _model(telemetry.get('actual_model'))
    except ValueError:
        record['actual_model'] = None
    if 'error' in result:
        record['error'] = _failure(record['status'], result['error'])
    elif result.get('answer', '').strip() != OUTPUT:
        record['error'] = '输出与指定文本不符'
    elif not record['total_ms'] or not record['output_chars']:
        record['error'] = '缺少有效计时'
    return record


def _request(url, model, index):
    # A socket idle timeout alone would allow indefinitely long event streams.
    # A fresh isolated subprocess bounds the entire request, including streaming.
    env = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'TMP', 'TEMP', 'TMPDIR',
                                     'LANG', 'LC_ALL') if k in os.environ}
    try:
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8',
                            str(Path(__file__).resolve()), '--sample'],
                           input=json.dumps([url, model, index]).encode(), capture_output=True,
                           env=env, timeout=TIMEOUT + 3)
        if p.returncode == 0:
            return json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        return {'error': '请求超时'}
    except (OSError, ValueError):
        pass
    return {'error': '本机测量进程异常'}


def _median(values):
    return round(statistics.median(values), 2) if values else None


def _summary(rows):
    valid = [r for r in rows if not r.get('error')]
    first = [r['first_ms'] for r in valid if r.get('first_ms') is not None]
    tokens = [r['output_tokens'] * 1000 / r['total_ms'] for r in valid if r.get('output_tokens')]
    return dict(sent=len(rows), matched=len(valid), first_count=len(first), first_ms=_median(first),
                total_ms=_median([r['total_ms'] for r in valid]),
                chars_s=_median([r['output_chars'] * 1000 / r['total_ms'] for r in valid]),
                tokens_s=_median(tokens) if len(tokens) == len(valid) else None,
                errors=dict(Counter(r['error'] for r in rows if r.get('error'))))


def run(url, model, progress=None, cancel=None):
    """One opt-in run of 10 alternating samples at each concurrency setting."""
    url, model = _url(url), _model(model)
    emit = progress or (lambda fraction, message: None)
    groups = []
    done = 0
    emit(0.0, '开始本机模型测试。')
    for lanes in (1, 4):
        rows = []
        def sample(index):
            if cancel and cancel.is_set():raise InterruptedError()
            return _request(url,model,index)
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=lanes) as pool:
            tasks = {pool.submit(sample, i): i for i in range(PER_LANE)}
            for future in as_completed(tasks):
                i = tasks[future]
                rows.append(dict(future.result(), index=i, kind='long' if i % 2 else 'short'))
                done += 1
                emit(done / REQUESTS, f'本机模型 · 最多 {lanes} 路 · 已完成 {done}/{REQUESTS} 次请求。')
        seconds = time.perf_counter() - start
        rows.sort(key=lambda r: r['index'])
        valid = [r for r in rows if not r.get('error')]
        chars = sum(r['output_chars'] for r in valid)
        by_input = {k: _summary([r for r in rows if r['kind'] == k]) for k in ('short', 'long')}
        groups.append(dict(lanes=lanes, rows=rows, elapsed_s=seconds, summary=_summary(rows),
                           by_input=by_input, effective_chars_s=round(chars / seconds, 2) if chars else None))
    observed = sorted({r['actual_model'] for g in groups for r in g['rows'] if r.get('actual_model')})
    return dict(protocol=PROTOCOL, model=model, observed_models=observed, max_tokens=LIMIT,
                stream_requested=True, timeout_s=TIMEOUT, groups=groups,
                server_settings='权重、量化、采样、后端和缓存设置由本机服务控制，未核实。')


def _num(value):
    return '—' if value is None else escape(f'{value:,}')


def render(data):
    """Safe self-contained fragment for the local result page."""
    model = escape(str(data['model']))
    observed = '、'.join(escape(str(m)) for m in data['observed_models']) or '未返回可识别的模型名'
    cards = []
    for group in data['groups']:
        summary = group['summary']
        details = []
        for k, label in (('short', '短输入'), ('long', '长输入')):
            row = group['by_input'][k]
            vals = [label, f"{_num(row['matched'])} / {_num(row['sent'])}",
                    _num(row['first_ms']), _num(row['total_ms']), _num(row['chars_s']), _num(row['tokens_s'])]
            details.append('<tr>' + ''.join('<td>' + v + '</td>' for v in vals) + '</tr>')
        errors = '，'.join(f'{escape(k)} {_num(n)} 次' for k, n in summary['errors'].items())
        title = '单路' if group['lanes'] == 1 else '最多四路同时发出'
        cards.append(f"""<article><h3>{title}</h3>
<p>整批有效速度 <b>{_num(group['effective_chars_s'])} 字符/秒</b>　符合要求 {_num(summary['matched'])} / {_num(summary['sent'])} 次</p>
<div class="lm-scroll"><table><thead><tr><th>输入</th><th>符合要求</th><th>首字 ms</th><th>完成 ms</th><th>字符/秒</th><th>Token/秒</th></tr></thead>
<tbody>{''.join(details)}</tbody></table></div>
<p>可测首字 {_num(summary['first_count'])} 次。{errors or '所有回复都与指定文本相符。'}</p></article>""")
    return f"""<section class="lm-test"><style>
.lm-test{{overflow-wrap:anywhere}}.lm-test article{{margin:14px 0;padding:14px 18px;border:1px solid #e9e4db;border-radius:14px;background:#fff}}
.lm-test h3{{margin:0}}.lm-test p{{line-height:1.7;font-size:14px;color:#625b52}}.lm-test b{{color:#ac3b0b}}
.lm-test .lm-scroll{{overflow:auto}}.lm-test table{{width:100%;border-collapse:collapse;font-size:14px;text-align:right;white-space:nowrap}}
.lm-test td,.lm-test th{{padding:8px;border-bottom:1px solid #ece7df;text-align:right}}.lm-test td:first-child,.lm-test th:first-child{{text-align:left}}
</style><h2>本机模型响应速度</h2>
<p>请求模型 <b>{model}</b>　服务返回 {observed}</p>
<p>每档短、长输入各五次，要求复述相同的英文短文。每次最多请求 {_num(data['max_tokens'])} 个输出 Token。没有符合要求的回复时不计算速度。</p>
{''.join(cards)}
<p>表中为单次请求的中位数，速度包含等待首字的时间。整批速度用符合要求的输出字符数除以整批用时，包含启动测量进程和失败请求。首字只统计收到流式正文的请求。缺少完整用量时不折算 Token。</p>
<p>{escape(data['server_settings'])} 首次请求可能包含模型加载。仅供诊断，不参与本机开发分。回环地址不能证明模型完全在本机推理。</p></section>"""


if __name__ == '__main__' and sys.argv[1:] == ['--sample']:
    print(json.dumps(_probe(*json.load(sys.stdin.buffer)), allow_nan=False))
