"""LebotBench 2.0 fixed local developer workflows. Uses only generated projects."""
import hashlib
import math
import multiprocessing
import platform
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from replay_work import Project, SCENES, job, require

LABELS = {'code': '修代码与回归测试', 'web': '构建网页与核对分页',
          'game': '游戏逻辑与输入回放', 'io': '恢复依赖与工作区索引'}
# rounds, duration, first measurement window, final window [start, stop)
MODES = {'smoke': (1, 2, (0, 1), (1, 2)),
         'quick': (3, 15, (0, 5), (10, 15)),
         'standard': (7, 900, (60, 360), (600, 900))}
RULE = '2.0-replay.1'
WEIGHTS = (0.40, 0.35, 0.25)
_CLOCK = time.perf_counter


def fingerprint():
    h = hashlib.sha256(RULE.encode())
    h.update(Path(__file__).with_name('replay_work.py').read_bytes().replace(b'\r\n', b'\n'))
    return h.hexdigest()


def _worker(conn, root):
    try:
        root.mkdir()
        project = Project(root)
        conn.send(('ready', None))
        while True:
            request = conn.recv()
            if request is None:
                break
            scene, start, seconds = request
            if seconds:
                counts = [0] * seconds
                done = 0
                end = start
                while end < start + seconds:
                    if done % 16 == 0 and conn.poll():
                        return  # parent cancelled, exited or disconnected
                    if scene == 'io':
                        require(done < 65536, '工作区写入次数达到保护上限')
                    job(project, scene)
                    end = _CLOCK()
                    idx = int(end - start)
                    if 0 <= idx < seconds:
                        counts[idx] += 1
                    done += 1
                conn.send(('bins', counts))
            else:
                job(project, scene)
                conn.send(('ms', (_CLOCK() - start) * 1000))
    except (EOFError, BrokenPipeError):
        pass
    except BaseException as exc:
        try:
            conn.send(('error', str(exc)[:250]))
        except OSError:
            pass
    finally:
        conn.close()


class _Workers:
    def __init__(self, root, cancel):
        self.root = root
        self.cancel = cancel
        self.procs, self.pipes = [], []

    def check(self):
        flag = self.cancel
        if flag is not None and (flag() if callable(flag) else flag.is_set()):
            raise InterruptedError('已取消本机测试。')

    def __enter__(self):
        ctx = multiprocessing.get_context('spawn')
        try:
            for i in range(4):
                self.check()
                a, b = ctx.Pipe()
                process = ctx.Process(target=_worker, args=(b, self.root / f'lane{i}'), daemon=True)
                try:
                    process.start()
                finally:
                    b.close()
                self.pipes.append(a)
                self.procs.append(process)
            self.collect(4, 'ready', _CLOCK() + 120)
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *exc):
        for pipe in self.pipes:
            try:
                pipe.send(None)
            except OSError:
                pass
            pipe.close()
        for proc in self.procs:
            proc.join(0.5)
            if proc.is_alive():
                proc.terminate()
                proc.join(2)
            proc.close()

    def collect(self, count, kind, deadline, tick=None):
        out = []
        for pipe in self.pipes[:count]:
            while not pipe.poll(0.12):
                self.check()
                if _CLOCK() > deadline:
                    raise TimeoutError('本机测试等待超时。')
                if tick:
                    tick()
            tag, data = pipe.recv()
            if tag != kind:
                raise RuntimeError(f'本机工作流异常，未生成成绩。{data}')
            out.append(data)
        return out

    def batch(self, scene, count):
        self.check()
        start = _CLOCK()
        for pipe in self.pipes[:count]:
            pipe.send((scene, start, 0))
        return max(self.collect(count, 'ms', start + 120))

    def sustain(self, seconds, report):
        self.check()
        start = _CLOCK()
        for pipe, scene in zip(self.pipes, SCENES):
            pipe.send((scene, start, seconds))
        last = -1

        def tick():
            nonlocal last
            elapsed = min(seconds, int(_CLOCK() - start))
            if elapsed > last:
                report(elapsed, seconds)
                last = elapsed

        return dict(zip(SCENES, self.collect(4, 'bins', start + seconds + 120, tick)))


def _metrics(raw):
    _, duration, early, late = MODES[raw['mode']]
    result = {}
    for name in SCENES:
        solo, four = [statistics.median(row[name][key] for row in raw['rounds'])
                      for key in ('solo_ms', 'four_ms')]
        bins = raw['bins'][name]
        beginning, final = [sum(bins[a:b]) / (b - a) for a, b in (early, late)]
        require(beginning > 0 and final > 0, '持续测试窗口未完成足够的工作，请重试。')
        result[name] = dict(solo_ms=solo, four_ms=four, four_tps=4000 / four,
                            early_tps=beginning, sustained_tps=final,
                            retention_pct=100 * final / beginning)
    return result


def run(mode='quick', progress=None, cancel=None):
    """Run the entire protocol in temporary, isolated, single-use workspaces."""
    require(mode in MODES, '未知测试模式')
    n, seconds, _, _ = MODES[mode]
    start = _CLOCK()
    emit = progress if progress is not None else lambda _fraction, _msg: None
    part = 0.65 if mode == 'quick' else 0.1
    with tempfile.TemporaryDirectory(prefix='lebot-replay-') as folder:
        root = Path(folder)
        require(shutil.disk_usage(folder).free >= 512 * 2**20, '临时目录的可用空间不足 512 MiB。')
        raw = dict(mode=mode, rule=RULE, fingerprint=fingerprint(), python=platform.python_version(),
                   duration_s=seconds, rounds=[], warmup={})
        emit(0.0, '正在准备四份独立项目。')
        with _Workers(root, cancel) as pool:
            for i in range(n + 1):
                order = SCENES[i % 4:] + SCENES[:i % 4]
                row = {}
                for j, name in enumerate(order):
                    phase = f'第 {i}/{n} 轮' if i else '热身'
                    emit(part * (i + j / 4) / (n + 1), phase + ' · ' + LABELS[name])
                    timing = {}
                    for k in ((1, 4) if (i + j) % 2 == 0 else (4, 1)):
                        timing['solo_ms' if k == 1 else 'four_ms'] = pool.batch(name, k)
                    row[name] = timing
                if i:
                    raw['rounds'].append(row)
                else:
                    raw['warmup'] = row

            def report(elapsed, total):
                left = total - elapsed
                emit(part + (1 - part) * elapsed / total, f'四项持续运行 · 还需约 {left//60}:{left%60:02d}')

            raw['bins'] = pool.sustain(seconds, report)
            pool.check()
    raw['elapsed_s'] = _CLOCK() - start
    raw['metrics'] = _metrics(raw)
    validate(raw)
    emit(1.0, '四项本机工作流已完成。')
    return raw


def _positive(value):
    return type(value) in (int, float) and 0 < value < 1e12 and math.isfinite(value)


def _protocol(raw):
    require(type(raw) is dict and raw.get('mode') in MODES, '无法识别的回放记录')
    require(raw.get('rule') == RULE and raw.get('fingerprint') == fingerprint(),
            '回放工作流与本版不匹配')
    require(type(raw.get('python')) is str and raw['python'], '缺少运行环境版本')
    return {k: raw[k] for k in ('mode', 'fingerprint', 'rule', 'python')}


def validate(raw):
    """Reject missing or inconsistent samples. No user self-report is proof of origin."""
    try:
        _protocol(raw)
        n, duration, _, _ = MODES[raw['mode']]
        require(raw['duration_s'] == duration and _positive(raw['elapsed_s']) and
                raw['elapsed_s'] >= duration, '测试时长不完整')
        require(type(raw['rounds']) is list and len(raw['rounds']) == n, '正式轮次缺失')
        for row in [raw['warmup'], *raw['rounds']]:
            require(set(row) == set(SCENES), '测试场景不完整')
            for scene in SCENES:
                timing = row[scene]
                require(set(timing) == {'solo_ms', 'four_ms'} and all(
                    _positive(t) for t in timing.values()), '耗时记录异常')
        require(set(raw['bins']) == set(SCENES), '持续场景不完整')
        for bins in raw['bins'].values():
            require(type(bins) is list and len(bins) == duration and all(
                type(v) is int and 0 <= v < 100000 for v in bins), '持续时段缺失')
        require(raw['metrics'] == _metrics(raw), '原始记录与汇总不一致')
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError('回放记录格式有误') from exc


def reference(records):
    """The caller checks machine identity, run dates and background load separately."""
    require(len(records) == 3, '参考文件需要三次完整测试')
    for raw in records:
        validate(raw)
    proto = _protocol(records[0])
    require(proto['mode'] != 'smoke' and all(_protocol(x) == proto for x in records),
            '参考记录需使用相同模式、工作流与运行环境版本')
    metrics = {
        scene: {key: statistics.median(r['metrics'][scene][key] for r in records)
                for key in ('solo_ms', 'four_tps', 'sustained_tps')}
        for scene in SCENES
    }
    return dict(proto, n=3, metrics=metrics)


def score(raw, ref):
    validate(raw)
    require(raw['mode'] != 'smoke' and _protocol(raw) == _protocol(ref) and ref.get('n') == 3,
            '参考文件版本或模式不匹配')
    try:
        relative = {}
        for scene in SCENES:
            point = ref['metrics'][scene]
            require(all(_positive(point[k]) for k in ('solo_ms', 'four_tps', 'sustained_tps')),
                    '参考值不完整')
            row = raw['metrics'][scene]
            relative[scene] = [point['solo_ms'] / row['solo_ms'],
                               row['four_tps'] / point['four_tps'],
                               row['sustained_tps'] / point['sustained_tps']]
        ratios = [statistics.geometric_mean(col) for col in zip(*relative.values())]
        value = 1e6 * math.exp(math.fsum(w * math.log(v) for w, v in zip(WEIGHTS, ratios)))
        return dict(score=round(value), ratios=ratios, scene_ratios=relative)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError('参考文件格式有误') from exc
