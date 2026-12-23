#!/usr/bin/env python3
"""LebotBench 本机版。运行一次预热和七轮完整测试，保存并打开本地报告。"""
import argparse
import datetime
import hashlib
from html import escape
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import webbrowser

import bench
import browserbench
import scoring

HERE = Path(__file__).resolve().parent
APP_VERSION = "0.2.0"
ROUNDS = 7
PARTS = ("同时做多件事", "逐个处理任务", "检查和运行代码", "从资料里找信息", "浏览器操作")


def load_base(path):
    if not path.is_file():
        raise ValueError("找不到 base.json。请完整解压下载包，保留所有文件。")
    source = path.read_bytes()
    base = scoring.verify(json.loads(source))
    if base["mode"] != "standard":
        raise ValueError("参考文件须包含完整测试。")
    if not isinstance(base.get("calibration_note", ""), str):
        raise ValueError("参考条件说明格式错误。")
    points = base.get("reference_points", [])
    if not isinstance(points, list) or any(
        not isinstance(pt, dict) or not isinstance(pt.get("name"), str)
        or not scoring.positive(pt.get("score")) for pt in points
    ):
        raise ValueError("参考设备列表格式错误。")
    if 'second_session' in base:
        second=scoring.verify(base.pop('second_session'),base)
        if second['mode']!='standard' or len(second['rounds'])!=7 or len(base['rounds'])!=7:
            raise ValueError('两次参考测试都应完成七轮。')
        base['rounds']+=second['rounds']
        for i,row in enumerate(base['rounds'],1):
            row['index']=i
        scoring.verify(base)
    return base, hashlib.sha256(source).hexdigest()


def runtime(env):
    return env["implementation"] + " " + env["python"]


def summarize(data, base, digest):
    if data["mode"] != "standard" or len(data["rounds"]) != ROUNDS:
        raise ValueError("需要跑完七轮才能生成报告。")
    ref_env = base["environment"]
    same = runtime(data["environment"]) == runtime(ref_env)
    scoring.verify(data, base if same else None)
    m = scoring.metrics(data, base)
    status = "完整测试" if same else "体验分"
    tips = []
    if not same:
        tips.append("你的 Python 版本和参考机不同。想更准确地比较，可以用 "
                    + runtime(ref_env) + " 重测。")
    if data["environment"]["browser"].startswith("System browser · "):
        tips.append("本次用系统默认浏览器完成网页操作。不同浏览器的速度可能不同。")
    if not m["quiet"]:
        tips.append("测试时电脑还在忙别的事。建议等同步和其他程序空闲后再测。")
    if m["cv"] > 5:
        tips.append("七轮成绩的波动超过了 5%，如果分数接近，建议再测一次。")
    return {
        "app_version": APP_VERSION,
        "status": status,
        "score": m["score"],
        "standard_runtime": runtime(ref_env),
        "reference_sha256": digest,
        "calibration_note": base.get("calibration_note") or "随包参考样本对应 100 万分。",
        "quiet": m["quiet"],
        "pre_cpu_pct": m["cpu"],
        "round_scores": m["raw_scores"],
        "cv_pct": m["cv"],
        "verified_tasks": m["checks"],
        "components": [
            {"name": name, "weight_pct": weight, "relative_speed": ratio}
            for name, weight, ratio in zip(PARTS, scoring.WEIGHTS["standard"], m["components"])
        ],
        "levels": m["levels"],
        "solo_ticket_ms": m["solo_ms"],
        "four_tickets_ms": m["team_ms"],
        "notes": tips,
    }


STYLE = """
:root{--ink:#25221f;--muted:#6b635a;--line:#e8e1d7;--accent:#c33e07;--orange:#f86723;--paper:#faf8f3}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
main{width:min(1080px,92%);margin:auto;padding:24px 0}
header,footer,.brand,.inline{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
header{margin:0 0 20px}
.brand{font-weight:800;font-size:22px;letter-spacing:-.8px}
.logo{display:flex;gap:3px;align-items:end;height:22px;transform:skewX(-10deg);margin-right:4px}
.logo i{width:6px;background:var(--orange);border-radius:2px;height:100%}
.logo i:first-child{height:42%}.logo i:nth-child(2){height:71%}
h1,h2,p{margin:0}h1,h2{font-size:19px;line-height:1.4}
p,small,footer,.muted{font-size:13px;color:var(--muted)}
p{margin-top:10px}
a{color:var(--accent);text-underline-offset:4px;font-weight:650}
.grid,.hero{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.hero,article{background:#fffefa;border:1px solid var(--line);border-radius:20px;padding:clamp(18px,2.6vw,32px);min-width:0;break-inside:avoid}
.hero{align-items:center;gap:clamp(22px,4vw,54px);margin-bottom:16px}
.hero>div{min-width:0}.hero h1{font-size:16px}
.pill{font-weight:550;color:var(--accent);background:#ffeadd;padding:4px 9px;font-size:12px;border-radius:12px;margin-left:8px;vertical-align:middle}
.score{font-size:clamp(38px,7vw,80px);font-weight:780;line-height:1.15;letter-spacing:-.055em;color:var(--accent);margin:9px 0 13px}
.chip{font-size:14px;font-weight:600}
.rank,.row{display:grid;gap:12px;align-items:center;margin-top:14px}
.rank{grid-template-columns:minmax(0,1.1fr) minmax(0,1.6fr) 5.8em;font-size:14px}
.rank b,.row b,td{text-align:right}
.me{color:var(--accent);font-weight:750}
.track{height:10px;border-radius:5px;background:#f0ebe3;position:relative}
.bar{display:block;border-top:10px solid #615c55;border-radius:5px}
.me .bar,.row .bar,.speed .bar{border-color:var(--orange)}
.hint{margin:0 0 16px;padding:12px 16px;background:#fff0df;border-left:3px solid var(--orange);color:#71380e;line-height:1.75}
.row{grid-template-columns:minmax(0,1.25fr) minmax(0,1fr) 4.5em;margin:19px 0;font-size:14px}
.row small{margin-left:6px}
.row b{color:var(--accent)}
.tick{position:absolute;top:-3px;height:16px;border-left:2px solid var(--ink)}
table{border-collapse:collapse;width:100%;margin:12px 0 8px;font-size:14px}
th,td{padding:7px 0;font-weight:550;border-bottom:1px solid var(--line)}
th{text-align:left}thead th{font-weight:400;font-size:12px;color:var(--muted)}
thead th:not(:first-child){text-align:right}
.speed{display:flex;align-items:center;justify-content:flex-end;gap:10px}
.speed .track{width:45%;height:7px}.speed .bar{border-top-width:7px}
.speed b{min-width:4.8em}
.detail{margin:16px 0}
.rounds{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-top:14px}
.rounds div{display:grid;gap:3px;background:#f6f2ec;padding:9px 4px;border-radius:8px;text-align:center}
.rounds b{font-size:clamp(12px,1.5vw,16px)}
footer{padding-top:12px;border-top:1px solid var(--line)}
@media(max-width:800px){
.grid,.hero{grid-template-columns:1fr}.score{font-size:clamp(36px,12vw,72px)}
.rounds{grid-template-columns:repeat(auto-fit,minmax(90px,1fr))}.rank,.row{gap:7px}
}
@media(max-width:400px){
.rank,.row,table{font-size:13px}.row small{display:block;margin:0}
.speed .track{width:25%}.rank{grid-template-columns:minmax(0,1fr) minmax(0,.8fr) 5.5em}
}
@media print{
@page{margin:12mm}
body{background:white;font-size:10pt;print-color-adjust:exact;-webkit-print-color-adjust:exact}
main{width:100%;padding:0}header{margin-bottom:10px}.hero,.grid{grid-template-columns:1fr 1fr;gap:12px}
article,.hero{padding:13px;border-radius:10px}
.score{font-size:38pt}.rank,.row,table,.rounds b{font-size:9pt}
p,small,footer,.muted{font-size:8pt}
.row,.rank{margin:10px 0;gap:6px}.rounds{grid-template-columns:repeat(7,1fr)}
a{display:none}th,td{padding:4px 0}.detail,.hint{margin:10px 0}
}
"""


def bar(value, maximum, mark=False):
    """Numeric widths only. Text values accompany each decorative bar."""
    tick = f'<i class="tick" style="left:{100 / maximum:.3f}%"></i>' if mark else ""
    return (f'<div class="track" aria-hidden="true"><i class="bar" '
            f'style="width:{100 * value / maximum:.3f}%"></i>{tick}</div>')


def render(data, summary, points):
    env = data["environment"]
    s = summary
    machines = [(s["score"], "本机", True)]
    machines.extend((pt["score"], pt["name"], False) for pt in points)
    machines.sort(key=lambda x: x[0], reverse=True)
    rankings = "".join(
        f'<div class="rank{" me" if local else ""}"><span>{escape(name)}</span>'
        f'{bar(score, machines[0][0])}<b>{score:,.0f}</b></div>'
        for score, name, local in machines
    )
    cap = max(1.15, max(c["relative_speed"] for c in s["components"]))
    parts = "".join(
        f'<div class="row"><span>{escape(c["name"])}<small>{c["weight_pct"]:d}%</small></span>'
        f'{bar(c["relative_speed"], cap, True)}<b>{c["relative_speed"]:.2f} ×</b></div>'
        for c in s["components"]
    )
    best = max(s["levels"], key=lambda row: row["tps"])
    levels = "".join(
        f'<tr><th scope="row">{row["lanes"]:d} 组</th><td><div class="speed">'
        f'{bar(row["tps"], best["tps"])}<b>{row["tps"]:,.1f}</b></div></td>'
        f'<td>{row["p95_ms"]:.2f} 毫秒</td></tr>' for row in s["levels"]
    )
    rounds = "".join(
        f'<div><small>第 {i} 轮</small><b>{value:,}</b></div>'
        for i, value in enumerate(s["round_scores"], 1)
    )
    notes = ""
    if s["notes"]:
        notes = '<p class="hint">' + " ".join(escape(t) for t in s["notes"]) + "</p>"
    os_name = {"Darwin": "macOS"}.get(env["os"], env["os"])
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>LebotBench · 本机报告 · {s['score']:,} 分</title>
<style>{STYLE}</style></head>
<body><main>
<header><div class="brand"><span aria-hidden="true" class="logo"><i></i><i></i><i></i></span>LebotBench</div>
<small>本机测试报告　{escape(data['finished'].replace('T', ' '))}</small></header>
<section class="hero">
<div>
<h1>本机综合分<span class="pill">{'版本不同' if s['status']=='体验分' else '已完成'}</span></h1>
<div class="score">{s['score']:,}</div>
<div class="chip">{escape(env['cpu'])} · {env['logical']:d} 逻辑核 · {env['ram_gib']:.1f} GiB</div>
<p>{escape(s['calibration_note'])}</p>
</div>
<div><h2>和参考电脑比一比</h2>{rankings}</div>
</section>
{notes}
<div class="grid">
<article><h2>哪些任务处理得快？</h2>
<p>黑线表示参考机速度，1.20 × 表示本机快 20%。</p>
{parts}
<p>任务旁的百分比表示它占总分的比重。每项取七轮速度的中间值，和参考机比较后算出综合分。</p>
</article>
<article><h2>同时做多少件事最快？</h2>
<p>这次让 {best['lanes']:d} 组任务一起跑时，电脑处理得最快，每秒完成 {best['tps']:,.1f} 个任务。</p>
<table><thead><tr><th scope="col">同时运行</th><th scope="col">每秒完成任务数</th><th scope="col">95% 的任务用时</th></tr></thead>
<tbody>{levels}</tbody></table>
<p>最后一列表示每 100 个任务中，约 95 个可以在这段时间内做完。各项都取七轮的中间值。</p></article>
</div>
<article class="detail">
<div class="inline"><h2>七轮得分</h2><span class="muted">波动 {s['cv_pct']:.1f}%　·　通过 {s['verified_tasks']:,} 个任务</span></div>
<div class="rounds">{rounds}</div>
<p>开始前处理器占用约 {s['pre_cpu_pct']:.1f}%。波动越小，说明这七轮的表现越稳定。</p>
<p>额外的代码修复任务不计分。修好一个问题用了 {s['solo_ticket_ms']:.0f} 毫秒，同时修四个问题共用 {s['four_tickets_ms']:.0f} 毫秒。</p>
<p>{escape(os_name)} {escape(env['version'])} · {escape(env['arch'])} · {escape(runtime(env))} · {escape(env['browser'])}</p>
</article>
<footer><span>LebotBench {APP_VERSION} · 计分规则 {escape(data['version'])} · 仅保存在本机</span>
<a href="result.json" download>保存原始记录</a></footer>
<p>测试使用预先写好的步骤。分数只反映电脑处理这些任务的速度，无法判断大模型生成文字有多快、回答有多好。</p>
</main></body></html>"""


def save(data, base, digest, folder):
    summary = summarize(data, base, digest)
    html = render(data, summary, base.get("reference_points", []))
    result = json.dumps(dict(data, summary=summary), ensure_ascii=False, indent=2, allow_nan=False)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "result.json").write_text(result + "\n", encoding="utf8")
    (folder / "LebotBench.html").write_text(html, encoding="utf8")
    return summary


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


def progress(_label, phase, *details):
    """Translate the existing runner's status events without changing its timers."""
    if details and details[0] == "pre-run CPU %":
        print(f"正在准备测试 · {phase} · 启动前处理器占用约 {statistics.median(details[1]):.1f}%", flush=True)
    elif phase == "warm-up":
        print("预热完成，开始记录七轮成绩。", flush=True)
    elif details and details[0] == "1 / 32 tasks/s":
        print(f"已完成 {phase} 轮　逐个处理时每秒 {details[1]:,} 个任务，32 组一起跑时每秒 {details[2]:,} 个任务", flush=True)
    else:
        print(phase, *details, flush=True)


def main(on_event=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="仅保存结果，不自动打开报告")
    parser.add_argument("--output-dir", type=Path, default=HERE / "results", metavar="目录",
                        help="在指定目录中创建时间子目录，默认使用程序旁的 results 文件夹")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit("请使用 Python 3.12 或更新版本。推荐 CPython 3.12.10。")
    base, digest = load_base(HERE / "base.json")
    try:
        browserbench._browser()
    except FileNotFoundError:
        raise SystemExit("未找到浏览器。请先安装 Chrome、Edge 或 Chromium。") from None
    destination = args.output_dir.expanduser().resolve()
    try:
        destination.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=destination):
            pass
    except OSError:
        raise SystemExit(f"无法写入 {destination}，请用 --output-dir 指定可写目录。") from None
    print("LebotBench · 正在检查本机环境。请保持接电，暂时避免其他高负载操作。", flush=True)
    if platform.python_implementation() + " " + platform.python_version() != runtime(base["environment"]):
        print("Python 版本与参考机不同，报告里会标明这一点。", flush=True)
    original_log = bench.log
    try:
        def notify(label, phase, *details):
            progress(label, phase, *details)
            if on_event:
                if details and details[0] == "pre-run CPU %":
                    on_event(("progress", 0.3, "电脑正在热身，请稍候。"))
                elif phase == "warm-up":
                    on_event(("progress", 1, "正在跑第 1 轮，共 7 轮。"))
                elif details and details[0] == "1 / 32 tasks/s":
                    done = int(phase.split("/")[0])
                    msg = f"正在跑第 {done + 1} 轮，共 7 轮。" if done < 7 else "七轮已完成，正在核对结果。"
                    on_event(("progress", 1 + done, msg))
        bench.log = notify
        data = bench.run("local", ROUNDS, 0, 32)
    finally:
        bench.log = original_log
    print("正在核对结果并生成本机报告。", flush=True)
    folder = destination / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    result = save(data, base, digest, folder)
    print(f"本机综合分 · {result['score']:,} 分")
    for tip in result["notes"]:
        print(tip)
    report = folder / "LebotBench.html"
    print("本机报告", report)
    print("测试记录", folder / "result.json", flush=True)
    opened = not args.no_open and open_report(report)
    if not args.no_open and not opened:
        print("报告已保存。请双击上面的 LebotBench.html 文件查看。")
    if opened:
        print("已向系统发送打开本机报告的请求。", flush=True)
    return report, opened


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("测试已取消。") from None
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, EOFError) as err:
        raise SystemExit(f"未完成测试，请检查文件是否完整、目录是否可写以及浏览器能否启动。\n{err}") from None
