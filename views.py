"""Portable reports. All untrusted labels are escaped; no scripts or fonts from a CDN."""

from html import escape
from statistics import geometric_mean
import health
import replay

VERSION = '2.0.1'

THEME = """
:root{color-scheme:light;--ink:#211f1d;--soft:#655f56;--paper:#f8f7f3;--accent:#fa5619;--deep:#be3c09;--line:#e8e5dd}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1080px,92vw);margin:auto;padding:22px 0 40px}
.top,.split,footer{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
.top{margin-bottom:20px;font-size:13px;color:var(--soft)}
.brand{font-size:23px;color:var(--ink);letter-spacing:-1px;font-weight:800;display:flex;align-items:center;gap:10px}
.brand em{font:600 12px/1.6 system-ui;letter-spacing:0;color:var(--deep);background:#ffe9db;padding:1px 8px;border-radius:7px}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(25px,4vw,36px);line-height:1.3;letter-spacing:-.04em}
h2{font-size:21px;letter-spacing:-.02em}h3{font-size:16px}
p{color:var(--soft);margin-top:7px}small{color:var(--soft);font-size:13px}
.panel{border-radius:20px;border:1px solid var(--line);background:white;padding:clamp(16px,3vw,28px);margin:16px 0}
.lead{display:grid;grid-template-columns:1fr 1fr;gap:32px;background:linear-gradient(124deg,#fff2e5,#fff 54%);align-items:center}
.hero-number{display:block;font-size:clamp(42px,7vw,76px);font-weight:810;letter-spacing:-.065em;line-height:1.25;margin:9px 0;color:var(--deep)}
.kicker{font-size:13px;font-weight:670;color:#ac390d;letter-spacing:.025em}
.pill{font-size:13px;border-radius:8px;padding:4px 10px;background:#f3f3eb;color:#615948}
.big{font-size:24px;display:block;margin-top:4px}
.band{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));margin-top:15px}
.kpi{background:#f8f7f3;border-radius:13px;padding:14px;overflow-wrap:anywhere}
.mini{font-size:13px}.sub{font-size:14px;color:#656058}
.chartline{display:grid;grid-template-columns:120px 1fr 65px;gap:14px;align-items:center;margin:13px 0;font-size:14px}
.chartline b{text-align:right}
.gauge{border-radius:20px;background:#f1eee8;height:10px;position:relative}
.gauge i{background:linear-gradient(90deg,#fa541a,#ff9d50);display:block;border-radius:20px;height:100%}
.gauge:after{content:'';position:absolute;width:2px;background:#514b42;left:var(--ref);top:-3px;bottom:-3px}
.gridtable{overflow-x:auto;margin-top:16px}
table{width:100%;border-spacing:0;font-size:14px;text-align:right;white-space:nowrap}
th,td{padding:13px 10px;border-bottom:1px solid var(--line)}
th{color:var(--soft);font-weight:500;background:#f9f8f5}td:first-child,th:first-child{text-align:left}
td:first-child{font-weight:650}tr:last-child td{border:0}
a{color:#ad390c;text-underline-offset:4px}
footer{font-size:13px;color:var(--soft);margin-top:22px}
.note{padding:12px 15px;background:#fff1e4;color:#884011;border-radius:10px;margin:15px 0 0;font-size:14px}
details summary{font-weight:620;cursor:pointer}
button,input,select,textarea{font:inherit}button{cursor:pointer}
:focus-visible{outline:3px solid #eb642f;outline-offset:3px}
@media(max-width:710px){.lead{grid-template-columns:1fr;gap:16px}.band{grid-template-columns:1fr 1fr}.chartline{grid-template-columns:102px 1fr 56px;gap:8px;font-size:13px}.kpi{padding:11px}.big{font-size:19px}h2{font-size:19px}.top{gap:5px}.brand{font-size:20px}td,th{padding:9px}}
@media print{.panel{break-inside:avoid}body{background:white}button{display:none}}
"""
BRAND = """<div class="brand"><svg width="34" height="34" viewBox="0 0 44 44" aria-hidden="true"><rect x="1" y="1" width="42" height="42" rx="13" fill="#fa5619"/><path d="M10 29a13 13 0 1 1 24 0M22 25l8-9" fill="none" stroke="white" stroke-linecap="round" stroke-width="3.6"/><circle cx="22" cy="25" r="3" fill="white"/></svg>LebotBench <em>2.0</em></div>"""


def page(title, stamp, body):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>{escape(title)} · LebotBench 2.0</title><style>{THEME}</style></head>
<body><main><div class="top">{BRAND}<span>{escape(title)}　·　{escape(stamp)}</span></div>{body}
<footer><span>LebotBench {VERSION}　·　报告保存在本机，未自动上传</span>
<span><a href="result.json" download>保存原始记录</a>　 <a href="https://github.com/bushushu2333/LebotBench/blob/v{VERSION}/METHOD.md" rel="noreferrer">测试方法 ↗</a></span></footer></main></body></html>"""


def fmt(n, d=1, suffix=''):
    return '未测' if n is None else f'{n:,.{d}f}' + suffix


def table(titles, rows):
    def cells(tag, values):
        return '<tr>' + ''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in values) + '</tr>'

    return (
        '<div class="gridtable"><table><thead>'
        + cells('th', titles)
        + '</thead><tbody>'
        + ''.join(cells('td', row) for row in rows)
        + '</tbody></table></div>'
    )


def kpi(label, value):
    return f'<div class="kpi"><small>{escape(str(label))}</small><b class="big">{escape(str(value))}</b></div>'


def device(e):
    return escape(f"{e['cpu']} · {e['logical']} 逻辑核 · {e['ram_gib']:g} GiB · {e['os']} {e['arch']}")


def hardware(doc):
    r = doc['replay']
    quick = r['mode'] == 'quick'
    label = '本机短测' if quick else '本机长测'
    s = doc['summary']
    retention = geometric_mean(row['retention_pct'] for row in r['metrics'].values())
    score = fmt(s['score'], 0) if s['score'] is not None else '已完成'
    bars = ''
    if s['score'] is not None:
        ratios = s['ratios']
        axis = 1.15 * max(1, *ratios)
        for name, num in zip(['单独做 · 40%', '同时做 · 35%', '连续做 · 25%'], ratios):
            bars += f'<div class="chartline"><span>{name}</span><span class="gauge" style="--ref:{100/axis:.2f}%"><i style="width:{100*num/axis:.2f}%"></i></span><b>{num:.2f} ×</b></div>'
        bars += '<small>竖线为参考机速度。1.20 × 表示快 20%。</small>'
    else:
        bars = f'<span class="kicker">四项工作连续运行 {r["duration_s"]} 秒</span><b class="hero-number">{retention:.1f}%</b><small>后段相对前段的处理速度，超过 100% 表示后段更快。</small>'
    text = f"""<section class="panel lead"><div><span class="kicker">{label}　·　{len(r['rounds'])} 轮　·　{r['duration_s']} 秒持续测试</span>
    <h1>{'本机开发参考分' if s['score'] is not None else '四项工作均已验证'}</h1>
    <b class="hero-number">{score}</b><p class="sub">{device(doc['environment'])}</p></div><div>{bars}</div></section>
    <section class="panel"><div class="split"><h2>四项工作各要多久？</h2><span class="pill">结束时的速度是开始时的 {retention:.1f}%</span></div>
    <p>单独做一份，看花了多少时间，越短越好。同时做四份，看每秒一共完成多少份，越多越好。</p>"""
    rows = []
    for key, d in r['metrics'].items():
        rows.append(
            (
                replay.LABELS[key],
                fmt(d['solo_ms'], 2, ' 毫秒'),
                fmt(d['four_tps'], 2, ' 份/秒'),
                fmt(d['early_tps'], 2),
                fmt(d['sustained_tps'], 2),
                fmt(d['retention_pct'], 1, '%'),
            )
        )
    text += table(
        ['测试项目', '做一份用时', '四份一起做', '开始时 · 份/秒', '结束时 · 份/秒', '结束时 / 开始时'], rows
    )
    windows = '前后各 5 秒' if quick else '第 2 至 6 分钟与第 11 至 15 分钟'
    text += f"""<p class="mini">连续做时，电脑同时处理四类工作，对比{windows}的平均速度。最后一列低于 100% 表示速度有所下降。</p>
    <p class="note">{escape(s['note'])}</p>
    <details style="margin-top:16px"><summary>这四项具体测什么？</summary>
    <p><b>{replay.LABELS['code']}</b>　修好订单里的优惠计算，再检查价格算得对不对。</p>
    <p><b>{replay.LABELS['web']}</b>　把商品筛选、排序，做成多页列表，再检查每个按钮。</p>
    <p><b>{replay.LABELS['game']}</b>　模拟角色跳跃、捡道具、碰到障碍，核对每关的结果。画面流畅度可在下方单独测。</p>
    <p><b>{replay.LABELS['io']}</b>　还原项目文件，把 128 个小文件里的内容整理成可搜索的目录。</p></details>
    <details style="margin-top:16px"><summary>每轮单独做一份的用时 · 毫秒</summary>"""
    text += table(
        ['轮次'] + [replay.LABELS[k] for k in replay.SCENES],
        [
            [i] + [fmt(row[k]['solo_ms'], 2) for k in replay.SCENES]
            for i, row in enumerate(r['rounds'], 1)
        ],
    )
    text += '</details></section>' + health.render(doc['preflight'], doc['monitor'])
    text += '<div class="panel"><h2>想知道自己的 AI 能做对多少？</h2><p>这次只测了电脑，没有调用 AI 模型。重新打开桌面程序，选择「测我的 AI」，可以把一道题发给常用的 AI，再把答案贴回本机验收。命令行可用 --studio。</p></div>'
    return page(label, doc['finished'], text)


def ai(doc):
    cfg = doc['manifest']
    text = f"""<div class="panel"><span class="kicker">AI 工作实测　·　{escape(cfg['track'])}　·　公开题</span>
    <h1>{escape(cfg['model'])} × {escape(cfg['harness'])}</h1>
    <p>{device(doc['environment'])}</p><p>{escape(cfg['provider'])}　·　每档 {cfg['questions']} 题 × {cfg['repeats']} 次　·　每题限时 {cfg['timeout']} 秒</p>
    <p class="mini">配置备注　{escape(cfg['profile'] or '未填写')}　 ·　题库 {cfg['suite'][:12]}</p>
    <p class="note">同一题可在限时内自检，只验收最终提交。成绩反映这套组合完成规则修复的表现。账号配额、推理设置或工具权限不同，不能据此给单个模型排名。</p></div>"""
    items = [p['summary'] for p in doc['outcomes']]
    text += '<section class="panel"><h2>开几路更合适？</h2>'
    text += table(
        [
            '同时进行',
            '合格',
            '交付分',
            '成功用时中位数',
            '计分产出 / 小时',
            '实际折算 / 小时',
            '每项合格成本',
        ],
        [
            [
                f"{s['k']} 路",
                f"{s['passed']}/{s['count']}",
                fmt(s['points']),
                fmt(s['median_s'], 2, ' 秒'),
                fmt(s['scored_per_hour']),
                fmt(s['actual_per_hour']),
                fmt(s['per_success'], 4, ' 美元') if s['passed'] else '无合格交付',
            ]
            for s in items
        ],
    )
    if doc['background_k']:
        text += f"<p class='note'>已测档位中，后台批处理建议先试 {doc['background_k']} 路。尚未做整小时持续验证。</p>"
    else:
        text += '<p class="note">当前数据不足或未达质量门槛，暂不推荐并发数。请在同一次完整测试中，选上逐题做和至少一种同时做多题的方式。</p>'
    text += '<p class="mini">交付分是限时合格百分比。计分产出把失败按整题时限计算，实际折算使用整批真实耗时。两者都不是整小时实测。费用缺失不按免费处理。</p></section>'
    if doc.get('interaction'):
        ui = doc['interaction']
        text += '<section class="panel"><h2>工作窗口响应</h2>'
        text += table(
            ['负载', '样本数', '较慢的 5% 起点'],
            [
                ['空闲' if k == '0' else k + ' 路', m['samples'], fmt(m['p95_ms'], 2, ' ms')]
                for k, m in ui['timings'].items()
            ],
        )
        if ui['suggested_k']:
            text += f"<p>考虑本机窗口响应后，建议先试 {ui['suggested_k']} 路。</p>"
        text += '<p class="mini">每 5 秒更新一次窗口文字，记录事件循环到界面空闲回调的延迟。这是桌面响应代理指标，无法测量键盘和显示器的物理延迟。样本不足不推荐。</p></section>'
    else:
        text += '<p class="mini">这次未记录前台窗口响应。后台批处理速度不能保证其他应用流畅。</p>'
    for outcome in doc['outcomes']:
        s = outcome['summary']
        text += f'<section class="panel"><h2>{s["k"]} 路 · 验收和等待时间</h2><div class="band">'
        for label, key in zip(['编程', '网页', '游戏'], ('code', 'web', 'game')):
            text += kpi(label + '合格率', fmt(s['families'].get(key), 1, '%'))
        text += kpi('三次都合格', fmt(s['stable_pct'], 1, '%')) + kpi(
            '较慢一成的起点', fmt(s['p90_s'], 2, ' 秒')
        )
        text += kpi('建立连接', fmt(s['connect_ms'], 0, ' ms')) + kpi(
            '首字等待', fmt(s['first_ms'], 0, ' ms')
        )
        text += kpi('完整请求', fmt(s['response_ms'], 0, ' ms')) + kpi('请求次数', fmt(s['requests'], 0))
        text += kpi('服务限流', fmt(s['limited'] if s['requests'] else None, 0))
        text += kpi('合计费用', fmt(s['cost_usd'], 4, ' 美元')) + '</div>'
        text += '<p>服务返回的模型名　' + escape('、'.join(s['actual_models']) or '未提供') + '</p>'
        text += '<p class="mini">时间均取中位数。首字等待包含网络、排队和生成。未收到流式正文时不推算。外部工具只统计能核实的字段。</p>'
        rows = [
            [i, j, r['id'], r['reason'], f"{r.get('checks',0)}/{r.get('total',0)}", fmt(r['seconds'], 2)]
            for i, b in enumerate(outcome['runs'], 1)
            for j, lane in enumerate(b, 1)
            for r in lane
        ]
        text += (
            '<details><summary>查看每道题的结果</summary>'
            + table(['批次', '工位', '题号', '结果', '检查项', '耗时 / 秒'], rows)
            + '</details>'
        )
        if outcome.get('monitor'):
            stats = outcome['monitor']['stats']
            text += (
                '<p>最低可用内存估计 '
                + fmt(stats.get('available_gib', {}).get('min'), 1, ' GiB')
                + '　·　CPU 占用中位数 '
                + fmt(stats.get('cpu_pct', {}).get('median'), 1, '%')
                + '</p>'
            )
        text += '</section>'
    return page('AI 交付报告', doc['finished'], text)
