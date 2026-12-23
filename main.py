"""LebotBench 2.0 · 离线开发跑分、环境诊断和可选的真实 AI 验收。"""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import health
import os
import webbrowser
import productivity as ai
import replay
import systeminfo
import views

APP_VERSION = views.VERSION


def windows_power(scheme):
    # Read only the standard scheme identifier. Localized powercfg output may
    # use an OEM code page, and custom scheme names can contain private text.
    known = {
        '381b4222-f694-41f0-9685-ff5bb260df2e': '平衡',
        '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c': '高性能',
        'a1841308-3541-4fab-bc81-f71556f20b4a': '节能',
    }
    return known.get(next((k for k in known if k in scheme.lower()), ''), '其他' if scheme else '未测')


def environment_info():
    info = systeminfo.info()
    if info['os'] == 'Windows':
        info['power'] = windows_power(info['power'])
    return info


def open_report(path):
    """Leave the saved files usable even without a graphical browser."""
    if os.name != "nt" and sys.platform != "darwin":
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
    if os.environ.get("SSH_CONNECTION") and not os.environ.get("DISPLAY"):
        return False
    try:
        return bool(webbrowser.open(path.resolve().as_uri(), new=2))
    except Exception:
        # The desktop handler is optional and may be a third-party browser.
        return False


def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def record(path):
    if path.stat().st_size > 64 * 2**20:
        raise ValueError('记录过大')
    return json.loads(path.read_bytes())


def calibrate(paths, provisional=False):
    """Produce a separate, labelled M4 comparison file. Does not mutate official scores."""
    docs = [record(p) for p in paths]
    if len(docs) != 3 or len({d['started'] for d in docs}) != 3:
        raise ValueError('需要三份独立测试结果。')
    for d in docs:
        e = d['environment']
        if (e['cpu'], e['model'], e['ram_gib']) != ('Apple M4', 'Mac16,10', 16.0):
            raise ValueError('参考机需要 Mac mini M4 16 GiB。')
        if not provisional:
            pre = d['preflight']
            if pre['seconds'] != 60 or not pre['quiet'] or d['replay']['mode'] != 'standard':
                raise ValueError('正式校准需要三次满足空闲条件的长测。')
    base = replay.reference([d['replay'] for d in docs])
    base.update(
        provisional=provisional,
        name='Mac mini M4 · 16 GB',
        sessions=[
            dict(
                started=d['started'],
                cpu=d['preflight']['cpu_median'],
                quiet=d['preflight']['quiet'],
                replay=d['replay'],
            )
            for d in docs
        ],
    )
    return base


def summarize(raw, path=None):
    replay.validate(raw)
    use = path or ROOT / ('reference-' + raw['mode'] + '.json')
    s = dict(score=None, ratios=None, reference_sha256=None)
    if not path and not use.is_file():
        s['note'] = (
            '目前还没有通过空闲校准的同版本长测基准。请直接比较用时和持续处理速度，短测与长测分别计算。'
        )
        return s
    base = record(use)
    if not path and (base['python'] != raw['python'] or platform.python_implementation() != 'CPython'):
        s['note'] = '运行环境与参考机不同。已保留全部实际速度，请用桌面发行包比较分数。'
        return s
    recovered = replay.reference([sample['replay'] for sample in base['sessions']])
    if any(base[k] != v for k, v in recovered.items()):
        raise ValueError('参考样本与汇总不符。')
    s.update(replay.score(raw, base))
    s['reference_sha256'] = hashlib.sha256(use.read_bytes()).hexdigest()
    s['note'] = ('使用自选参考文件。' if path else '') + (
        'Mac mini M4 暂作 100 万分参考。校准时还有后台程序运行，分数只适合比较同一版、同一模式。'
        if base['provisional']
        else '参考 Mac mini M4 的三次空闲长测设为 100 万分。'
    )
    return s


def save(parent, doc, page):
    folder = parent.expanduser().resolve() / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    data = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / 'result.json').write_text(data + '\n', encoding='utf8')
    report = folder / 'LebotBench.html'
    report.write_text(page, encoding='utf8')
    print('本机报告', report, flush=True)
    return report


def hardware(mode, dest, progress, reference=None, cancel=None):
    doc = dict(app_version=APP_VERSION, kind='hardware', started=stamp(), environment=environment_info())

    def pre(f, msg):
        if cancel is not None and cancel.is_set():
            raise InterruptedError('已停止')
        progress(0.16 * f, msg)

    doc['preflight'] = health.preflight(60 if mode == 'standard' else 6, pre)
    sensor = health.Monitor().start()
    try:
        raw = replay.run(mode, lambda f, msg: progress(0.16 + 0.82 * f, msg), cancel)
    finally:
        doc['monitor'] = sensor.stop()
    doc.update(replay=raw, finished=stamp(), summary=summarize(raw, reference))
    if doc['summary']['score'] is not None:
        print(f"开发参考分 · {doc['summary']['score']:,}", flush=True)
    progress(0.995, '正在保存本地报告。')
    return save(dest, doc, views.hardware(doc))


def agent_run(cfg, dest, progress):
    doc = dict(app_version=APP_VERSION, kind='agents', started=stamp(), environment=environment_info())
    doc.update(ai.run(cfg, progress, monitor=health.Monitor), finished=stamp())
    return save(dest, doc, views.ai(doc))


def local_run(url, model, dest, progress, cancel=None):
    import localmodel

    doc = dict(app_version=APP_VERSION, kind='localmodel', started=stamp(), environment=environment_info())
    doc.update(local=localmodel.run(url, model, progress, cancel=cancel), finished=stamp())
    return save(dest, doc, views.page('本机模型实测', doc['finished'], localmodel.render(doc['local'])))


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, default=Path.home() / 'LebotBench' / 'Reports')
    p.add_argument('--no-open', action='store_true', help='只保存报告')
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        '--mode', choices=['quick', 'standard'], default='quick', help='短测或 15 分钟持续长测'
    )
    group.add_argument('--studio', action='store_true', help='使用本机网页手动验收任意 AI 工具的回答')
    group.add_argument('--ai', action='store_true', help='通过指定模型接口或已信任的本机适配器完成任务')
    group.add_argument('--local-model', action='store_true', help='本机回环服务专项，共 20 次请求')
    group.add_argument('--compare', type=Path, nargs=2, help='比较两份同组 AI 记录')
    group.add_argument('--calibrate', type=Path, nargs=3, help='使用三份空闲长测建立参考文件')
    group.add_argument('--check', type=Path, help='复核本机或 AI 的 result.json 汇总')
    p.add_argument('--reference', type=Path, help='自定义本机参考文件')
    p.add_argument(
        '--endpoint', default='', help='提供 Chat Completions 的服务地址，认证使用 LEBOTBENCH_API_KEY'
    )
    p.add_argument('--adapter', default='', help='只运行自己信任的本机适配器')
    p.add_argument('--harness', default='')
    p.add_argument('--model', default='')
    p.add_argument('--profile', default='', help='不含账号或密钥的版本、推理档、配额备注')
    p.add_argument('--strategy', choices=['single', 'review'], default='single')
    p.add_argument('--suite', choices=['sample', 'trial', 'full'], default='sample')
    p.add_argument('--lanes', default='1', help='并发档，例如 1,2,4,8')
    p.add_argument('--timeout', type=int, default=600)
    p.add_argument('--max-tokens', type=int, default=1400)
    p.add_argument('--max-usd', type=float, help='每题金额上限，仅供可强制执行的外部适配器')
    p.add_argument('--non-stream', action='store_true', help='服务不支持流式响应时使用')
    p.add_argument('--confirm-calls', type=int, help='确认本次最大请求数，适配器按启动次数，可能收费')
    return p


def check(doc, reference=None):
    if doc.get('app_version') not in ('2.0.0', APP_VERSION):
        raise ValueError('发行版本不符')
    if doc.get('kind') == 'hardware':
        s = summarize(doc['replay'], reference)
        if s != doc['summary']:
            raise ValueError('本机分数与记录不符')
    elif doc.get('kind') == 'agents':
        info = doc['manifest']
        if info['suite'] != ai.digest() or info['levels'] != [r['summary']['k'] for r in doc['outcomes']]:
            raise ValueError('题库或档位不符')
        for row in doc['outcomes']:
            if row['summary'] != ai.summarize(
                row['runs'], row['summary']['k'], info['scale'], info['timeout']
            ):
                raise ValueError('交付分与记录不符')
        if doc['background_k'] != ai.recommend([r['summary'] for r in doc['outcomes']]):
            raise ValueError('推荐并发不符')
    else:
        raise ValueError('此类报告没有可复算的汇总。')


def main(on_event=None, argv=None, cancel=None):
    p = parser()
    args = p.parse_args(argv)
    if sys.version_info < (3, 12):
        p.error('源码运行需要 Python 3.12+，普通用户请下载桌面版。')
    dest = args.output_dir.expanduser().resolve()

    def progress(fraction, message):
        print(message, flush=True)
        if on_event:
            on_event(('progress', min(8, fraction * 8), message))

    if args.studio:
        import studio

        studio.start(dest, not args.no_open)
        return None, False
    if args.calibrate:
        base = calibrate(args.calibrate)
        dest.mkdir(parents=True, exist_ok=True)
        name = dest / 'reference-standard.json'
        with name.open('x', encoding='utf8') as f:
            json.dump(base, f, ensure_ascii=False, indent=2)
        print(name)
        return None, False
    if args.check:
        check(record(args.check), args.reference)
        print('汇总与记录相符。来源及实际模型身份仍需独立核实。')
        return None, False
    if args.compare:
        x, y = map(record, args.compare)
        for doc in [x, y]:
            check(doc)
        print('两份自报记录的交付分差值，仅比较组合。')
        for k in map(int, args.lanes.split(',')):
            diff, ci = ai.paired(x, y, k)
            note = '样本较少，只作描述'
            if ci:
                note = f'配对差值的 95% 区间 [{ci[0]:+.1f}, {ci[1]:+.1f}]'
                if ci[0] <= 0 <= ci[1]:
                    note += ' · 尚未分出高下'
            print(f'{k} 路 · 第一组减第二组 {diff:+.1f} 个百分点 · {note}')
        return None, False
    if args.ai or args.local_model:
        if not args.model:
            p.error('请先指定 --model')
        calls = 20
        if args.ai:
            if args.harness in ('codex', 'claude') and not args.adapter:
                args.adapter = str(ROOT / ('adapter_' + args.harness + '.py'))
            if (
                args.max_usd is not None
                and args.adapter
                and Path(args.adapter).name in ('adapter_codex.py', 'adapter_claude.py')
            ):
                p.error('内置适配器无法执行硬性金额上限。')
            cfg = ai.Settings(
                args.model,
                args.endpoint,
                args.strategy,
                args.adapter,
                args.harness,
                args.suite,
                tuple(map(int, args.lanes.split(','))),
                args.timeout,
                args.max_tokens,
                not args.non_stream,
                args.profile,
                args.max_usd,
            )
            calls = cfg.manifest()['total'] * (2 if args.strategy == 'review' else 1)
        unit = '次本机适配器启动，工具内部调用次数由适配器控制' if args.adapter else '次请求'
        print(f'本次最多 {calls} {unit}。模型服务可能收费，订阅和接口费用由提供商决定。', flush=True)
        if calls != args.confirm_calls:
            p.error(f'未发出请求。核对费用及服务地址后，可加入 --confirm-calls {calls} 确认。')
        if args.ai:
            report = agent_run(cfg, dest, progress)
        else:
            report = local_run(args.endpoint, args.model, dest, progress)
    else:
        report = hardware(args.mode, dest, progress, args.reference, cancel)
    opened = not args.no_open and open_report(report)
    return report, opened


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit('已取消。') from None
    except (ValueError, KeyError, RuntimeError, OSError, EOFError) as exc:
        raise SystemExit(f'测试未完成。{exc}') from None
