"""Versioned AI task schedule, independent grading and wall-clock accounting."""

from concurrent.futures import ThreadPoolExecutor
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
import hashlib
import json
import math
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import time
import threading

from agent_io import endpoint
import challenges

ROOT = Path(__file__).resolve().parent
GROUPS = ('code', 'web', 'game')
LEVELS = (1, 2, 4, 8)


def digest():
    sha = hashlib.sha256()
    for p in sorted(ROOT.glob('challenges*.py')):
        sha.update(p.read_bytes().replace(b'\r\n', b'\n'))
    return sha.hexdigest()


def percentile(seq, p):
    xs = sorted(x for x in seq if x is not None)
    return xs[math.ceil(len(xs) * p) - 1] if xs else None


def plan(scale):
    if scale == 'sample':
        return 1, 1
    if scale == 'trial':
        return 8, 2
    if scale == 'full':
        return 24, 3
    raise ValueError('未知题量')


def schedule(scale, k, repeat):
    count, n = plan(scale)
    if k not in LEVELS or k > count or not 0 <= repeat < n:
        raise ValueError('题量与并发档不匹配。')
    catalog = challenges.catalog()
    tasks = {t['id']: t for t in catalog}
    if scale == 'sample':
        ids = ['code-01']
    elif scale == 'trial':
        ids = ['code-01', 'web-04', 'game-06', 'code-08', 'web-02', 'code-05', 'game-01', 'code-03']
    else:
        # At eight lanes each gets one task per family. Rotate difficulty.
        ids = [f'{GROUPS[g]}-{1+(i+g*3)%8:02d}' for g in range(3) for i in range(8)]
    lanes = [ids[i::k] for i in range(k)]
    result = []
    for i, lane in enumerate(lanes):
        j = (repeat + i * repeat) % len(lane)
        seq = lane[j:] + lane[:j]
        if repeat % 2:
            seq.reverse()
        result.append([tasks[name] for name in seq])
    return result


@dataclass(frozen=True)
class Settings:
    model: str
    url: str = ''
    strategy: str = 'single'
    adapter: str = ''
    harness: str = ''
    scale: str = 'sample'
    levels: tuple = (1,)
    timeout: int = 600
    limit: int = 1400
    stream: bool = True
    profile: str = ''
    max_usd: float | None = None
    token: str | None = field(default=None, repr=False)
    cancel: object = field(default_factory=threading.Event, repr=False, compare=False)
    responsiveness: object = field(default=None, repr=False, compare=False)

    def check(self):
        count, _ = plan(self.scale)
        if (
            not self.levels
            or len(set(self.levels)) != len(self.levels)
            or any(k not in LEVELS or k > count for k in self.levels)
        ):
            raise ValueError('请选择有效并发档。')
        for name in (self.model, self.harness, self.profile):
            if re.search(r'(?i)(?:sk-|ghp_|github_pat_|bearer |api[_-]?key[ =:])', name):
                raise ValueError('请勿在名称和配置备注中填写凭证。')
        if (
            not self.model.strip()
            or len(self.model) > 150
            or len(self.profile) > 180
            or len(self.harness) > 150
        ):
            raise ValueError('请检查模型名与配置标签。')
        if not 1 <= self.timeout <= 3600 or not 32 <= self.limit <= 16384:
            raise ValueError('请检查超时和输出上限。')
        if self.adapter:
            if self.max_usd is not None and Path(self.adapter).name in (
                'adapter_codex.py',
                'adapter_claude.py',
            ):
                raise ValueError('内置工具不能强制限制金额。')
            if (
                self.url
                or not Path(self.adapter).is_file()
                or not self.harness
                or self.strategy != 'single'
            ):
                raise ValueError('外部工具需指定本机适配器和名称，不能同时指定接口或复核策略。')
            if self.max_usd is not None and (not math.isfinite(self.max_usd) or self.max_usd <= 0):
                raise ValueError('无效的外部预算。')
        else:
            if self.max_usd is not None:
                raise ValueError('内置接口无法硬性锁定美元账单，请使用能执行上限的适配器。')
            if self.strategy not in ('single', 'review'):
                raise ValueError('未知策略')
            endpoint(self.url)
            if self.harness:
                raise ValueError('直连模式使用内置工具，请勿填写外部 Harness 名称。')

    def manifest(self):
        self.check()
        count, n = plan(self.scale)
        return dict(
            model=self.model,
            harness=(
                self.harness
                if self.adapter
                else ('LebotBench · 双次复核' if self.strategy == 'review' else 'LebotBench · 一次提交')
            ),
            adapter_sha256=(
                hashlib.sha256(Path(self.adapter).read_bytes()).hexdigest() if self.adapter else None
            ),
            provider=endpoint(self.url)[0].hostname if self.url else '外部工具',
            profile=self.profile,
            stream=self.stream if not self.adapter else None,
            scale=self.scale,
            levels=list(self.levels),
            timeout=self.timeout,
            max_usd=self.max_usd,
            max_tokens=self.limit if not self.adapter else None,
            questions=count,
            repeats=n,
            total=count * n * len(self.levels),
            suite=digest(),
            schedule='2.0-r1',
            track='外部预算声明' if self.max_usd else '等时',
        )


def execute(cfg, task):
    """Only a locally selected executable can be an adapter. No shell command templates."""
    if cfg.cancel.is_set():
        raise InterruptedError()
    with tempfile.TemporaryDirectory(prefix='lebot-task-') as folder:
        env = os.environ.copy()
        key = env.pop('LEBOTBENCH_API_KEY', '') if cfg.token is None else cfg.token
        env.pop('LEBOTBENCH_API_KEY', None)
        if cfg.adapter and os.name != 'nt':
            env['LEBOTBENCH_ADAPTER_GROUP'] = '1'
        python = [sys.executable, '-I', '-B', '-X', 'utf8']
        msg = dict(model=cfg.model, prompt=task['prompt'], timeout=cfg.timeout)
        if cfg.adapter:
            p = Path(cfg.adapter).resolve()
            cmd = python + [str(p)] if p.suffix.lower() == '.py' else [str(p)]
            msg.update(id=task['id'], max_usd=cfg.max_usd)
        else:
            cmd = python + [str(ROOT / 'agent_io.py')]
            msg.update(token=key, url=cfg.url, strategy=cfg.strategy, stream=cfg.stream, limit=cfg.limit)
        with tempfile.TemporaryFile(dir=folder) as out:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                cwd=folder,
                env=env,
                stdout=out,
                stderr=subprocess.DEVNULL,
                start_new_session=os.name != 'nt',
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            try:
                payload = json.dumps(msg, ensure_ascii=False).encode('utf8')
                deadline = time.monotonic() + cfg.timeout
                while True:
                    if cfg.cancel.is_set():
                        raise InterruptedError()
                    try:
                        proc.communicate(
                            payload, timeout=max(0.01, min(0.25, deadline - time.monotonic()))
                        )
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic() >= deadline:
                            raise
                        payload = None
            except BaseException:
                if proc.poll() is None:
                    if os.name == 'nt':
                        try:
                            subprocess.run(
                                [
                                    str(Path(os.environ['SystemRoot']) / 'System32/taskkill.exe'),
                                    '/PID',
                                    str(proc.pid),
                                    '/T',
                                    '/F',
                                ],
                                timeout=5,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW,
                            )
                        except (OSError, subprocess.TimeoutExpired):
                            pass
                    else:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    if proc.poll() is None:
                        proc.kill()
                proc.wait()
                raise
            finally:
                if cfg.adapter and os.name != 'nt':
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            out.seek(0)
            reply = out.read(160001)
            if proc.returncode or len(reply) > 160000:
                raise ValueError()
        return json.loads(reply)


def number(x):
    return type(x) in (float, int) and 0 <= x < 1e12


def attempt(cfg, task, invoke=execute):
    t = time.monotonic()
    row = dict(
        id=task['id'],
        category=task['category'],
        passed=False,
        reason='工具未返回有效结果',
        cost_usd=None,
        traces=[],
        answer=None,
    )
    try:
        item = invoke(cfg, task)
        if not isinstance(item, dict):
            raise ValueError()
        if number(item.get('cost_usd')) and cfg.adapter:
            row['cost_usd'] = item['cost_usd']
        if not cfg.adapter:
            row['traces'] = item.get('traces', [])
        if cfg.max_usd is not None and (
            item.get('budget_enforced') is not True
            or row['cost_usd'] is None
            or row['cost_usd'] > cfg.max_usd
        ):
            row['reason'] = '预算无法核实或超支'
        elif 'error' in item:
            row['reason'] = '外部工具报错' if cfg.adapter else item['error']
        elif isinstance(item.get('answer'), str) and len(item['answer']) <= 24000:
            row['answer'] = item['answer']
    except InterruptedError:
        raise
    except subprocess.TimeoutExpired:
        row['reason'] = '超时'
    except (ValueError, OSError, TypeError, RecursionError):
        pass
    row['seconds'] = time.monotonic() - t
    if row['seconds'] > cfg.timeout:
        row.update(reason='超时', answer=None)
    return row


def adjudicate(row):
    answer = row.pop('answer', None)
    if answer is not None:
        verdict = challenges.grade(row['id'], answer)
        row.update(
            passed=verdict['passed'],
            reason=verdict['reason'] if not verdict['passed'] else '合格',
            checks=verdict['checks'],
            total=verdict['total'],
        )
    return row


def batch(cfg, k, repeat, invoke=execute):
    # Grade after the entire timed batch. Never feed hidden feedback back into a task.
    lanes = schedule(cfg.scale, k, repeat)
    start = time.monotonic()

    def lane(items):
        rows = []
        for task in items:
            if cfg.cancel.is_set():
                raise InterruptedError()
            offset = time.monotonic() - start
            row = attempt(cfg, task, invoke)
            row['offset'] = offset
            rows.append(row)
        return rows

    with ThreadPoolExecutor(max_workers=k) as pool:
        try:
            rows = list(pool.map(lane, lanes))
        except BaseException:
            cfg.cancel.set()
            raise
    for group in rows:
        for row in group:
            adjudicate(row)
    return rows


def summarize(batches, k, scale, timeout):
    _, n = plan(scale)
    if len(batches) != n:
        raise ValueError('缺失测试批次')
    totals = []
    flat = []
    for rep, groups in enumerate(batches):
        expected = schedule(scale, k, rep)
        if len(groups) != k:
            raise ValueError('并发工位不完整')
        wall = penalty = 0
        for group, items in zip(groups, expected):
            if [r['id'] for r in group] != [t['id'] for t in items]:
                raise ValueError('工位任务不匹配')
            prev = extra = 0
            for row, task in zip(group, items):
                elapsed = row['seconds']
                if (
                    not number(row['offset'])
                    or not number(elapsed)
                    or row['offset'] + 1e-5 < prev
                    or type(row['passed']) != bool
                    or row['category'] != task['category']
                    or (row['passed'] and elapsed > timeout)
                ):
                    raise ValueError('任务时间或验收记录异常')
                prev = row['offset'] + elapsed
                if not row['passed']:
                    extra += max(0, timeout - elapsed)
            wall = max(wall, prev)
            penalty = max(penalty, prev + extra)
            flat.extend(group)
        if not wall:
            raise ValueError('缺少计时')
        totals.append(
            dict(real_s=wall, scored_s=penalty, ok=sum(r['passed'] for group in groups for r in group))
        )
    ok = [r for r in flat if r['passed']]
    families = {}
    for key in GROUPS:
        rows = [r['passed'] for r in flat if r['category'] == key]
        if rows:
            families[key] = 100 * sum(rows) / len(rows)
    by_id = defaultdict(list)
    for row in flat:
        by_id[row['id']].append(row['passed'])
    prices = [r['cost_usd'] for r in flat]
    cost = sum(prices) if all(number(p) for p in prices) else None
    traces = [t for r in flat for t in r['traces']]

    def center(key):
        vals = [t[key] for t in traces if number(t.get(key))]
        return median(vals) if vals else None

    models = sorted({t['actual_model'] for t in traces if t.get('actual_model')})
    seconds = [r['seconds'] for r in ok]
    return dict(
        k=k,
        count=len(flat),
        passed=len(ok),
        points=100 * len(ok) / len(flat),
        families=families,
        stable_pct=100 * sum(all(xs) for xs in by_id.values()) / len(by_id) if n >= 3 else None,
        median_s=median(seconds) if seconds else None,
        p90_s=percentile(seconds, 0.90),
        batches=totals,
        actual_per_hour=3600 * len(ok) / sum(x['real_s'] for x in totals),
        scored_per_hour=3600 * len(ok) / sum(x['scored_s'] for x in totals),
        cost_usd=cost,
        per_success=cost / len(ok) if cost is not None and ok else None,
        errors=dict(Counter(r['reason'] for r in flat if not r['passed'])),
        requests=len(traces) if traces else None,
        actual_models=models,
        limited=sum(t.get('status') == 429 for t in traces),
        connect_ms=center('connect_ms'),
        first_ms=center('first_ms'),
        response_ms=center('total_ms'),
    )


def recommend(summaries):
    base = next((s for s in summaries if s['k'] == 1), None)
    if not base or len(summaries) < 2 or any(s['count'] < 72 for s in summaries):
        return None
    eligible = [
        s
        for s in summaries
        if s['points'] >= max(80, base['points'] - 5)
        and min(s['families'].values()) >= 70
        and '预算无法核实或超支' not in s['errors']
    ]
    if not eligible:
        return None
    best = max(s['scored_per_hour'] for s in eligible)
    return min(s['k'] for s in eligible if s['scored_per_hour'] >= 0.95 * best)


def run(cfg, progress=None, invoke=execute, monitor=None):
    info = cfg.manifest()
    outcomes = []
    done = 0
    for k in cfg.levels:
        if cfg.cancel.is_set():
            raise InterruptedError()
        batches = []
        if cfg.responsiveness is not None:
            cfg.responsiveness.begin(k)
        sensor = monitor() if monitor else None
        if sensor:
            sensor.start()
        try:
            for rep in range(info['repeats']):
                if progress:
                    progress(done / info['total'], f'同时进行 {k} 项 · 第 {rep+1} 批')
                batches.append(batch(cfg, k, rep, invoke))
                done += info['questions']
        finally:
            health = sensor.stop() if sensor else None
        outcomes.append(
            dict(summary=summarize(batches, k, cfg.scale, cfg.timeout), runs=batches, monitor=health)
        )
    if progress:
        progress(1, '已完成本地验收。')
    result = dict(
        manifest=info, outcomes=outcomes, background_k=recommend([o['summary'] for o in outcomes])
    )
    if cfg.responsiveness is not None:
        result['interaction'] = cfg.responsiveness.summary([o['summary'] for o in outcomes])
    return result


def paired(a, b, k):
    """Descriptive paired difference, clustered by question, not a causal attribution."""
    x, y = a['manifest'], b['manifest']
    for field in ('suite', 'schedule', 'scale', 'timeout', 'max_usd', 'track', 'questions', 'repeats'):
        if x[field] != y[field]:
            raise ValueError('题库、时间或预算分组不一致')
    if x['suite'] != digest() or k not in x['levels'] or k not in y['levels']:
        raise ValueError('缺少共同的测试档位或题库不匹配')

    def points(doc):
        runs = next(r['runs'] for r in doc['outcomes'] if r['summary']['k'] == k)
        s = summarize(runs, k, x['scale'], x['timeout'])
        grouped = defaultdict(list)
        for rep in runs:
            for lane in rep:
                for row in lane:
                    grouped[row['id']].append(row['passed'])
        return s, {name: sum(v) * 100 / len(v) for name, v in grouped.items()}

    sa, va = points(a)
    sb, vb = points(b)
    diff = sa['points'] - sb['points']
    if x['scale'] != 'full':
        return diff, None
    rng = random.Random(23)
    bins = [[va[t] - vb[t] for t in va if t.startswith(key + '-')] for key in GROUPS]
    samples = sorted(
        sum(sum(rng.choices(group, k=len(group))) for group in bins) / len(va) for _ in range(4000)
    )
    return diff, (samples[99], samples[3899])


class Responsiveness:
    """A desktop-only UI event-loop delay probe, not a monitor scan-out measurement."""

    def __init__(self):
        self.k = 0
        self.lock = threading.Lock()
        self.values = defaultdict(list)

    def begin(self, k):
        with self.lock:
            self.k = k

    def sample(self, k, ms):
        with self.lock:
            if k == self.k and number(ms):
                self.values[k].append(round(ms, 2))

    def summary(self, summaries):
        with self.lock:
            data = {
                str(k): dict(samples=len(v), p95_ms=percentile(v, 0.95)) for k, v in self.values.items()
            }
        out = dict(timings=data, suggested_k=None, limit_ms=None)
        if data.get('0', {}).get('samples', 0) < 15:
            return out
        limit = min(150, 2 * max(50, data['0']['p95_ms']))
        out['limit_ms'] = limit
        allowed = [
            s
            for s in summaries
            if data.get(str(s['k']), {}).get('samples', 0) >= 15 and data[str(s['k'])]['p95_ms'] <= limit
        ]
        out['suggested_k'] = recommend(allowed)
        return out
