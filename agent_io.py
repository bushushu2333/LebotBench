"""One explicitly requested Chat Completions call. Never follow a redirect with credentials."""

import http.client
import json
import os
import ssl
import sys
import time
from urllib.parse import urlsplit

MAX_BYTES = 2_000_000


def endpoint(url):
    u = urlsplit(url)
    if not u.hostname or u.username is not None or u.password is not None or u.query or u.fragment:
        raise ValueError("请使用不含密钥和查询参数的服务地址。")
    if u.scheme != 'https' and not (
        u.scheme == 'http' and u.hostname in ('localhost', '127.0.0.1', '::1')
    ):
        raise ValueError("远程接口须使用 HTTPS，本机服务可用 HTTP。")
    if u.path.rstrip('/').endswith('/chat/completions'):
        return u, u.path.rstrip('/')
    return u, u.path.rstrip('/') + '/chat/completions'


def call(url, model, messages, *, timeout=90, stream=True, limit=800, key=''):
    u, path = endpoint(url)
    cls = http.client.HTTPSConnection if u.scheme == 'https' else http.client.HTTPConnection
    kwargs = {}
    if u.scheme == 'https' and sys.platform == 'darwin' and os.path.isfile('/etc/ssl/cert.pem'):
        kwargs['context'] = ssl.create_default_context(cafile='/etc/ssl/cert.pem')
    c = cls(u.hostname, u.port, timeout=timeout, **kwargs)
    body = json.dumps(
        dict(model=model, messages=messages, stream=stream, max_tokens=limit), ensure_ascii=False
    ).encode()
    headers = {'Content-Type': 'application/json', 'Accept': 'text/event-stream, application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    started = time.perf_counter()
    elapsed = lambda: round((time.perf_counter() - started) * 1000, 2)
    log = dict(
        input_bytes=len(body), first_ms=None, actual_model='', output_tokens=None, input_tokens=None
    )
    try:
        c.connect()
        log['connect_ms'] = elapsed()
        c.request('POST', path, body=body, headers=headers)
        r = c.getresponse()
        log.update(headers_ms=elapsed(), status=r.status)
        if not 200 <= r.status < 300:
            return dict(error='HTTP ' + str(r.status), telemetry=log)
        parts = []

        def consume(obj, live):
            if obj.get('error'):
                raise ValueError()
            if isinstance(obj.get('model'), str):
                log['actual_model'] = obj['model'][:140]
            usage = obj.get('usage') or {}
            for field, name in [
                ('completion_tokens', 'output_tokens'),
                ('prompt_tokens', 'input_tokens'),
            ]:
                if type(usage.get(field)) is int and usage[field] >= 0:
                    log[name] = usage[field]
            for item in obj.get('choices', [])[:1]:
                msg = item.get('delta' if live else 'message') or {}
                content = msg.get('content')
                if isinstance(content, str) and content:
                    if live and not parts:
                        log['first_ms'] = elapsed()
                    parts.append(content)

        if 'text/event-stream' in r.getheader('Content-Type', ''):
            left = MAX_BYTES
            complete = False
            while left > 0:
                row = r.readline(min(65536, left))
                if not row:
                    break
                left -= len(row)
                if not row.startswith(b'data:'):
                    continue
                data = row[5:].strip()
                if data == b'[DONE]':
                    complete = True
                    break
                event = json.loads(data)
                consume(event, True)
                if any(ch.get('finish_reason') for ch in event.get('choices', [])):
                    complete = True
            if not complete:
                raise ValueError()
        else:
            blob = r.read(MAX_BYTES + 1)
            if len(blob) > MAX_BYTES:
                raise ValueError()
            consume(json.loads(blob), False)
        answer = ''.join(parts)
        if not answer or len(answer.encode('utf8')) > 50000:
            return dict(error='模型未返回有效文本', telemetry=log)
        log['output_chars'] = len(answer)
        if key and key in log['actual_model']:
            log['actual_model'] = ''
        return dict(answer=answer, telemetry=log)
    except TimeoutError:
        return dict(error='服务超时', telemetry=log)
    except ssl.SSLError:
        return dict(error='安全连接失败', telemetry=log)
    except (OSError, http.client.HTTPException):
        return dict(error='连接失败', telemetry=log)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return dict(error='响应格式异常', telemetry=log)
    finally:
        log['total_ms'] = elapsed()
        c.close()


def run(cfg):
    messages = [{'role': 'user', 'content': cfg['prompt']}]
    traces = []
    for step in range(2 if cfg['strategy'] == 'review' else 1):
        item = call(
            cfg['url'],
            cfg['model'],
            messages,
            timeout=cfg['timeout'],
            stream=cfg['stream'],
            limit=cfg['limit'],
            key=cfg.get('token', ''),
        )
        traces.append(item['telemetry'])
        if 'error' in item:
            return dict(error=item['error'], traces=traces)
        if step == 0 and cfg['strategy'] == 'review':
            messages.extend(
                [
                    {'role': 'assistant', 'content': item['answer']},
                    {
                        'role': 'user',
                        'content': '请独立复核以上修改是否符合所有需求及边界条件，只输出符合原约定的最终 JSON。',
                    },
                ]
            )
    return dict(answer=item['answer'], traces=traces)


if __name__ == '__main__':
    print(json.dumps(run(json.load(sys.stdin.buffer)), allow_nan=False))
