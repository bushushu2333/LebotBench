"""LebotBench 2 • best-effort, local, passive host telemetry.

Use bytes/counters internally. Persist only the public fields converted to the
units named in each key. No network, serial numbers, user paths or process list.
"""
from __future__ import annotations

import ctypes as ct
from array import array
from html import escape
import math
import os
from pathlib import Path
import re
import shutil
import statistics as stats
import subprocess
import tempfile
import threading
import time

import systeminfo

OS = systeminfo.OS
GIB = 2**30
MIB = 2**20


def _text(path):
    try:
        return Path(path).read_text(errors='replace').strip()
    except OSError:
        return ''


def _command(*args):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=1.8, check=True,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return result.stdout.decode('utf8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return ''


def _percentile(values, p):
    if values:
        return sorted(values)[max(0, math.ceil(len(values)*p)-1)]


def _mac_disk(raw):
    counters = {}
    # Per physical IOBlockStorageDriver, without partition double counting.
    for k, label in (('read', 'Read'), ('write', 'Write')):
        for key, item in ((k, 'Bytes'), (k+'_ops', 'Operations'), (k+'_time', 'Total Time')):
            values = re.findall(r'"' + item + r' \(' + label + r'\)"\s*=\s*(\d+)', raw)
            if values:
                counters[key] = sum(map(int, values))
    return counters


def _linux_disk():
    disks = []
    for p in Path('/sys/block').glob('*'):
        if not (p/'device').exists():
            continue
        nums = _text(p/'stat').split()
        if len(nums) >= 8:
            disks.append(list(map(int, nums[:8])))
    if not disks:
        return {}
    a = [sum(col) for col in zip(*disks)]
    return dict(read=512*a[2], write=512*a[6], read_ops=a[0], write_ops=a[4],
                read_time=1_000_000*a[3], write_time=1_000_000*a[7])


class _WindowsDisk:
    """Raw PDH counters, including paging I/O (not just the pagefile)."""
    def __init__(self):
        self.lib = ct.windll.pdh
        self.query = ct.c_void_p()
        self.counters = {}
        if self.lib.PdhOpenQueryW(None, 0, ct.byref(self.query)):
            return
        for key, name in (
            ('read', r'\PhysicalDisk(_Total)\Disk Read Bytes/sec'),
            ('write', r'\PhysicalDisk(_Total)\Disk Write Bytes/sec'),
            ('page_in', r'\Memory\Pages Input/sec'),
            ('page_out', r'\Memory\Pages Output/sec'),
        ):
            c = ct.c_void_p()
            if self.lib.PdhAddEnglishCounterW(self.query, name, 0, ct.byref(c)) == 0:
                self.counters[key] = c

    def read(self):
        out = {}
        if not self.query or self.lib.PdhCollectQueryData(self.query):
            return out
        class Raw(ct.Structure):
            _fields_ = [('status', ct.c_uint32), ('time', ct.c_uint32*2),
                        ('first', ct.c_longlong), ('second', ct.c_longlong),
                        ('count', ct.c_uint32)]
        for key, counter in self.counters.items():
            value = Raw()
            if not self.lib.PdhGetRawCounterValue(counter, None, ct.byref(value)) and value.status in (0, 1):
                out[key] = value.first
        return out

    def close(self):
        if self.query:
            self.lib.PdhCloseQuery(self.query)
            self.query = None


class _Disk:
    def __init__(self):
        self.win = None
        if OS == 'Windows':
            try:
                self.win = _WindowsDisk()
            except (OSError, AttributeError):
                pass

    def read(self):
        try:
            if OS == 'Darwin':
                return _mac_disk(_command('/usr/sbin/ioreg','-c','IOBlockStorageDriver','-r','-l','-d','1'))
            if OS == 'Linux':
                return _linux_disk()
            if self.win:
                return self.win.read()
        except (OSError, ValueError, AttributeError):
            pass
        return {}

    def close(self):
        if self.win:
            self.win.close()


def _io_diff(before, after, elapsed):
    if elapsed <= 0:
        return {}
    delta = {k: after[k]-before[k] for k in before.keys() & after.keys() if after[k] >= before[k]}
    result = {}
    if 'read' in delta and 'write' in delta:
        result.update({k+'_mib_s': round(delta[k]/elapsed/MIB, 3) for k in ['read', 'write']})
        result['io_mib_s'] = round((delta['read']+delta['write'])/elapsed/MIB, 3)
    if all(k in delta for k in ('read_time','write_time','read_ops','write_ops')):
        ops = delta['read_ops'] + delta['write_ops']
        if ops:
            result['disk_ms'] = round((delta['read_time']+delta['write_time']) / 1e6 / ops, 3)
    for key in ['page_in', 'page_out', 'swap_in', 'swap_out']:
        if key in delta:
            result[key+'_pages_s'] = round(delta[key]/elapsed, 2)
    return result


def _ticks():
    try:
        return systeminfo.cpu_ticks()
    except (OSError, RuntimeError, IndexError, ValueError, AttributeError):
        return None


def _busy(a, b):
    if not a or not b:
        return None
    ticks = b[0]-a[0]
    idle = b[1]-a[1]
    if ticks > 0 and 0 <= idle <= ticks:
        return round(100*(1-idle/ticks), 2)


def _idle_summary(cpu, io, window):
    med = round(stats.median(cpu), 2) if cpu else None
    p95 = _percentile(cpu, .95)
    # At least 90% of the requested seconds need a reading on both signals.
    enough = window > 0 and min(len(cpu), len(io)) >= math.ceil(.9*window)
    high = sum(v >= 20 for v in io)
    disk_busy = bool(io and high >= math.ceil(.2*len(io)))
    return dict(seconds=window, cpu_median=med, cpu_p95=p95, cpu_pct=cpu, io_mib_s=io,
                io_busy=disk_busy if io else None, coverage_ok=enough,
                quiet=bool(enough and med <= 10 and p95 <= 20 and not disk_busy))


def preflight(seconds, progress=None):
    """Observe the host without generating synthetic work. No privileged probes."""
    window = int(seconds)
    if not 1 <= window <= 300 or seconds != window:
        raise ValueError('预检时长需为 1 至 300 秒的整数。')
    disk = _Disk()
    cpu, io = [], []
    try:
        start = time.monotonic()
        old = disk.read()
        prior = _ticks()
        last = time.monotonic()
        for i in range(window):
            if progress:
                progress(i/window, f'正在检查电脑是否空闲，还需 {window-i} 秒。')
            time.sleep(max(0, start+i+1-time.monotonic()))
            new = disk.read()
            sample = _ticks()
            now = time.monotonic()
            value = _busy(prior, sample)
            if value is not None:
                cpu.append(value)
            delta = _io_diff(old, new, now-last)
            if 'io_mib_s' in delta:
                io.append(delta['io_mib_s'])
            prior, old, last = sample, new, now
    finally:
        disk.close()
    if progress:
        progress(1.0, '已记录测试前的电脑负载。')
    return _idle_summary(cpu, io, window)


def _mac_memory():
    # vm_statistics64_t from mach/vm_statistics.h. Use only revision 1 fields,
    # only when the kernel reports the necessary word count.
    lib = ct.CDLL('/usr/lib/libSystem.B.dylib')
    words = (ct.c_uint64 * 64)()
    count = ct.c_uint(128)
    if lib.host_statistics64(lib.mach_host_self(), 4, ct.byref(words), ct.byref(count)):
        return {}
    out = {}
    if count.value >= 4:
        p = ct.cast(words, ct.POINTER(ct.c_uint32))
        out['available_gib'] = round((p[0]+p[2])*os.sysconf('SC_PAGE_SIZE')/GIB, 3)
    if count.value >= 32:
        out.update(swap_in=words[14], swap_out=words[15])
    for name, key in [(b'kern.memorystatus_vm_pressure_level', 'pressure'),
                      (b'hw.memsize', 'ram_gib')]:
        value, size = ct.c_uint64(), ct.c_size_t(8)
        if lib.sysctlbyname(name, ct.byref(value), ct.byref(size), None, 0) == 0:
            out[key] = round(value.value/GIB, 3) if key == 'ram_gib' else value.value
    return out


def _memory():
    try:
        if OS == 'Darwin':
            return _mac_memory()
        if OS == 'Windows':
            buf = (ct.c_ulonglong*8)()
            buf[0] = 64
            if ct.windll.kernel32.GlobalMemoryStatusEx(buf):
                return dict(ram_gib=round(buf[1]/GIB, 3), available_gib=round(buf[2]/GIB, 3))
        if OS == 'Linux':
            mem = {row.split(':')[0]: int(row.split()[1]) for row in _text('/proc/meminfo').splitlines()
                   if row.startswith(('MemAvailable:', 'MemTotal:', 'SwapFree:', 'SwapTotal:'))}
            out = {k: round(mem[m]/MIB, 3) for m, k in [('MemTotal','ram_gib'),('MemAvailable','available_gib')]
                   if m in mem}
            vm = {row.split()[0]: int(row.split()[1]) for row in _text('/proc/vmstat').splitlines()
                  if row.startswith(('pswpin ', 'pswpout '))}
            if 'pswpin' in vm and 'pswpout' in vm:
                out.update(swap_in=vm['pswpin'], swap_out=vm['pswpout'])
            return out
    except (OSError, IndexError, ValueError, AttributeError):
        pass
    return {}


def _linux_cpu():
    result, temps = {}, []
    for sensor in sorted(Path('/sys/class/hwmon').glob('hwmon*')):
        if _text(sensor/'name') in {'coretemp','k10temp','cpu_thermal','zenpower','x86_pkg_temp'}:
            for path in sensor.glob('temp*_input'):
                raw = _text(path)
                if raw.isdigit() and 0 < int(raw) < 150000:
                    temps.append(int(raw)/1000)
    if not temps:
        for zone in Path('/sys/class/thermal').glob('thermal_zone*'):
            if 'cpu' in _text(zone/'type').lower() or _text(zone/'type') == 'x86_pkg_temp':
                raw = _text(zone/'temp')
                if raw.isdigit() and 0 < int(raw) < 150000:
                    temps.append(int(raw)/1000)
    if temps:
        result['cpu_c'] = max(temps)
    freqs = [_text(p/'scaling_cur_freq') for p in Path('/sys/devices/system/cpu/cpufreq').glob('policy*')]
    mhz = [int(f)/1000 for f in freqs if f.isdigit() and int(f)>0]
    if mhz:
        result['cpu_mhz'] = round(stats.mean(mhz))
    return result


def _win_cpu():
    # PROCESSOR_POWER_INFORMATION has six ULONGs per logical processor.
    # CurrentMhz is the OS-reported policy reading, not a thermal sensor.
    count = os.cpu_count() or 1
    if count > 8192:
        return {}
    rows = ((ct.c_uint32*6) * count)()
    if ct.windll.powrprof.CallNtPowerInformation(11, None, 0, ct.byref(rows), ct.sizeof(rows)):
        return {}
    active = [r[2] for r in rows if 0 < r[2] < 50_000]
    return {'cpu_mhz':round(stats.mean(active))} if active else {}


def _win_gpu():
    import winreg
    out = {}
    base = r'SYSTEM\CurrentControlSet\Control\Video'
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as keys:
        for i in range(min(winreg.QueryInfoKey(keys)[0], 64)):
            try:
                with winreg.OpenKey(keys, winreg.EnumKey(keys, i)+r'\0000') as dev:
                    name = winreg.QueryValueEx(dev,'DriverDesc')[0]
                    if not isinstance(name, str) or not name:
                        continue
                    if 'Basic Display' in name or 'Remote Display' in name:
                        continue
                    out.setdefault('gpu', name[:120])
                    size = winreg.QueryValueEx(dev,'HardwareInformation.qwMemorySize')[0]
                    if isinstance(size, int) and 0 < size < 1024*GIB and name[:120] == out['gpu']:
                        out['vram_gib'] = round(size/GIB, 2)
                        break
            except OSError:
                continue
    return out


def _gpu():
    if OS == 'Darwin':
        props = _command('/usr/sbin/ioreg', '-r','-c','IOAccelerator','-d','1','-l')
        names = re.findall(r'"model"\s*=\s*"([^"]+)"', props)
        util = re.findall(r'"Device Utilization %"\s*=\s*(\d+)', props)
        result = {}
        if names:
            result['gpu'] = names[0][:120]
            if names[0].startswith('Apple '):
                result['shared_memory'] = True
        if len(util) == 1 and int(util[0]) <= 100:
            result['gpu_pct'] = int(util[0])
        return result
    paths = [Path('/usr/bin/nvidia-smi')] if OS == 'Linux' else [
        Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/nvidia-smi.exe',
        Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'NVIDIA Corporation/NVSMI/nvidia-smi.exe']
    for path in paths:
        if path.is_absolute() and path.is_file():
            raw = _command(str(path), '--query-gpu=name,memory.total,memory.used,temperature.gpu,utilization.gpu',
                           '--format=csv,noheader,nounits')
            if not raw.strip():
                continue
            cols = [s.strip() for s in raw.splitlines()[0].split(',')]
            if len(cols)==5:
                out = {'gpu':cols[0][:120]}
                for key, v in zip(('vram_gib','vram_used_gib','gpu_c','gpu_pct'),cols[1:]):
                    if v.isdigit():
                        out[key]=round(int(v)/1024, 2) if 'gib' in key else int(v)
                return out
    if OS == 'Windows':
        return _win_gpu()
    if OS == 'Linux':
        # The DRM driver name is a fallback when PCI marketing names are absent.
        for card in sorted(Path('/sys/class/drm').glob('card[0-9]*')):
            if not re.fullmatch('card[0-9]+',card.name):
                continue
            dev = card/'device'
            driver = _text(dev/'uevent')
            m = re.search(r'^DRIVER=(.*)$',driver, re.M)
            if m:
                out = {'gpu':m[1][:100]+' · 驱动'}
                for name,key in [('mem_info_vram_total','vram_gib'),('mem_info_vram_used','vram_used_gib')]:
                    v = _text(dev/name)
                    if v.isdigit() and int(v)>0:
                        out[key] = round(int(v)/GIB, 2)
                return out
    return {}


def _peek(fn):
    try:
        return fn()
    except (OSError, IndexError, KeyError, ValueError, TypeError, AttributeError, RuntimeError):
        return {}


def _range(values):
    if not values:
        return {}
    return {'min':min(values), 'median':round(stats.median(values), 3), 'max':max(values)}


class Monitor:
    """A one-second observer for the suite. Battery-intensive GPU polling is slower."""
    def __init__(self):
        self._end = threading.Event()
        self._worker = threading.Thread(target=self._sample, daemon=True, name='lebot-health')
        self._rows = []
        self._count = 0
        self._stride = 1
        self._signals = {}
        self._device = {}
        self._failed = False
        self._volume = tempfile.gettempdir()

    def start(self):
        self._worker.start()
        return self

    def _record(self, sample):
        # Long multi-hour AI runs can otherwise overflow the report reader.
        # Keep exact per-second values in compact arrays for the summaries,
        # downsample only the displayed raw timeline after 2,048 readings.
        for key, value in sample.items():
            if key not in self._signals:
                self._signals[key] = array('d')
            self._signals[key].append(value)
        if self._count % self._stride == 0:
            self._rows.append(sample)
            if len(self._rows) > 2048:
                self._stride *= 2
                self._rows = self._rows[::2]
        self._count += 1

    def _sample(self):
        disk = _Disk()
        try:
            start = time.monotonic()
            previous, prior, last, gpu_due = {}, None, start, start
            while not self._end.is_set():
                wake = time.monotonic()
                sample = _memory()
                data = disk.read()
                for counter in ['swap_in','swap_out']:
                    if counter in sample:
                        data[counter] = sample.pop(counter)
                cpu = _ticks()
                now = time.monotonic()
                sample.update(_io_diff(previous, data, now-last))
                load = _busy(prior, cpu)
                if load is not None:
                    sample['cpu_pct'] = load
                previous, prior, last = data, cpu, now
                if OS == 'Linux':
                    sample.update(_peek(_linux_cpu))
                if OS == 'Windows':
                    sample.update(_peek(_win_cpu))
                if now >= gpu_due:
                    gpu = _peek(_gpu)
                    for key in ('gpu','shared_memory','vram_gib'):
                        if key in gpu:
                            self._device[key] = gpu.pop(key)
                    sample.update(gpu)
                    gpu_due = now + 10
                try:
                    usage = shutil.disk_usage(self._volume)
                    sample.update(disk_free_gib=round(usage.free/GIB, 3), disk_total_gib=round(usage.total/GIB, 3))
                except OSError:
                    pass
                try:
                    rss = systeminfo.rss_mib()
                    if rss is not None:
                        sample['runner_rss_mib'] = rss
                except (OSError, AttributeError, RuntimeError):
                    pass
                sample['elapsed_s'] = round(now-start, 3)
                self._record(sample)
                self._end.wait(max(.05, 1.0-(time.monotonic()-wake)))
        except Exception:
            # Missing platform facilities must never invalidate the timed work.
            self._failed = True
        finally:
            disk.close()

    def stop(self):
        self._end.set()
        if self._worker.ident is not None:
            self._worker.join(timeout=5)
        rows = list(self._rows)
        ranges = {k:_range(v) for k,v in self._signals.copy().items()}
        return dict(os=OS, device=dict(self._device), samples=rows, stats=ranges,
                    sample_count=self._count, sample_stride=self._stride,
                    incomplete=self._failed or self._worker.is_alive())


_THEME = """
<style>
#lb-health,#lb-trial{font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;color:#231f1c;letter-spacing:0;background:#fff;border-radius:20px;border:1px solid #ede9e3;padding:clamp(16px,3vw,28px);margin:18px 0}
#lb-health *,#lb-trial *{box-sizing:border-box}
#lb-health h2,#lb-trial h2{margin:0;font-size:21px;line-height:1.35;font-weight:750;color:#25211d}
#lb-health p,#lb-trial p{margin:8px 0 0;line-height:1.7;font-size:14px;color:#625d56}
#lb-health .lh-overview,#lb-trial .lh-overview{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
#lb-health .lh-chip,#lb-trial .lh-chip{font-size:12px;line-height:1.5;padding:4px 9px;border-radius:8px;background:#fff0e7;color:#9a350e;font-weight:650}
#lb-health .lh-quiet{background:#e5f6ee;color:#17664b}
#lb-health .lh-cells,#lb-trial .lh-cells{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:#eae7e2;border-radius:14px;border:1px solid #eae7e2;overflow:hidden;margin-top:18px}
#lb-health .lh-tile,#lb-trial .lh-tile{display:flex;flex-direction:column;gap:4px;min-width:0;background:#fcfbf8;padding:14px 16px}
#lb-health .lh-tile span,#lb-trial .lh-tile span{font-size:13px;color:#635e57}
#lb-health .lh-tile b,#lb-trial .lh-tile b{font-size:18px;font-variant-numeric:tabular-nums;font-weight:700;line-height:1.3;overflow-wrap:anywhere;color:#26211e}
#lb-health .lh-tile small,#lb-trial .lh-tile small{font-size:12px;color:#746e67;overflow-wrap:anywhere}
#lb-health .lh-alert{margin:15px 0 0;padding:10px 15px;border-radius:10px;font-size:14px;background:#fff4e9;color:#82320b}
#lb-health details{margin-top:16px}
#lb-health summary{cursor:pointer;font-size:14px;font-weight:600;color:#914016}
#lb-health svg{display:block;width:100%;height:70px;background:#fcfbf8;border-radius:10px;margin:10px 0 0}
#lb-trial .lh-controls{margin-top:16px;display:flex;gap:8px;flex-wrap:wrap}
#lb-trial button,#lb-trial .lh-export{font:inherit;font-weight:650;cursor:pointer;text-decoration:none;border-radius:11px;padding:10px 15px;color:#271f1a;background:#fff;border:1px solid #dfdad1}
#lb-trial button:first-child{color:white;background:#ce430c;border-color:#ce430c}
#lb-trial button:hover,#lb-trial .lh-export:hover{filter:brightness(.96)}
#lb-trial button:focus-visible,#lb-trial .lh-export:focus-visible{outline:3px solid #feab80;outline-offset:3px}
#lb-trial button:disabled{opacity:.6;cursor:default}
#lb-trial [hidden]{display:none!important}
#lb-trial canvas{width:100%;height:auto;display:block;aspect-ratio:16/9;border-radius:14px;margin:14px auto 0;background:#153a4a}
#lb-trial progress{width:100%;height:9px;accent-color:#ed5417;margin:8px 0}
#lb-trial .lh-renderer{font-size:12px;overflow-wrap:anywhere}
#lb-trial .lh-export{display:inline-block;margin-top:12px}
@media(max-width:720px){
#lb-health .lh-cells,#lb-trial .lh-cells{grid-template-columns:repeat(2,minmax(0,1fr))}
#lb-health .lh-tile,#lb-trial .lh-tile{padding:12px}
#lb-health .lh-tile b,#lb-trial .lh-tile b{font-size:16px}
#lb-trial .lh-controls button{flex:1 1 135px}
}
@media print{#lb-trial .lh-controls,#lb-trial .lh-export,#lb-trial canvas{display:none!important}}
</style>"""


def _fmt(x, unit='', digits=1):
    if not isinstance(x, (float, int)) or not math.isfinite(x):
        return '未测'
    return f'{x:,.{digits}f}'+unit


def _tile(name, value, hint):
    return ('<div class="lh-tile"><span>'+escape(name)+'</span><b>'+escape(value)+
            '</b><small>'+escape(hint)+'</small></div>')


def _chart(rows):
    values = [r['cpu_pct'] for r in rows if isinstance(r.get('cpu_pct'), (int,float))]
    if len(values)<2:
        return ''
    points = ' '.join(f'{i*600/(len(values)-1):.1f},{100-max(0,min(100,v)):.1f}'
                      for i,v in enumerate(values))
    return ('<svg role="img" aria-label="处理器占用，从开始到结束，纵轴零到百分之百" '
            'viewBox="0 0 600 100" preserveAspectRatio="none">'
            '<line x1="0" y1="50" x2="600" y2="50" stroke="#e0dcd5" stroke-dasharray="3 5"/>'
            '<polygon points="0,100 '+points+' 600,100" fill="#ffe2cd"/>'
            '<polyline points="'+points+'" stroke="#e55215" vector-effect="non-scaling-stroke" '
            'stroke-width="1.6" stroke-linejoin="round" fill="none"/></svg>')


def render(preflight_dict, monitor_dict):
    """Static report with optional, user-initiated WebGL preview."""
    from health_graphics import PREVIEW
    before, during = preflight_dict or {}, monitor_dict or {}
    rows, readings = during.get('samples', []), during.get('stats', {})
    device, host = during.get('device', {}), during.get('os', OS)
    def measure(key, stat='median'):
        return readings.get(key, {}).get(stat)
    def value(key, stat='median', unit='', digits=1):
        return _fmt(measure(key,stat), unit, digits)
    quiet = before.get('quiet') is True
    tag = '空闲预检通过' if quiet else ('日常负载' if before.get('coverage_ok') else '预检数据不足')
    chip = 'lh-chip lh-quiet' if quiet else 'lh-chip'
    shared = device.get('shared_memory')
    gpu_hint = ('与系统共用内存' if shared else '显存容量 '+_fmt(device.get('vram_gib'), ' GiB'))
    mac = host == 'Darwin'
    mem_hint = '空闲与非活跃页估算' if mac else '最低可用内存'
    low, total = measure('available_gib','min'), measure('ram_gib')
    tips = []
    if not quiet:
        tips.append('比较电脑时，请先保存工作，退出其他软件，等下载和同步结束后再测。')
    if during.get('incomplete'):
        tips.append('部分系统读数缺失，监测结果仅供参考。')
    if (measure('pressure','max') or 0)>=2:
        tips.append('macOS 曾报告内存压力升高。多开项目时，建议一起观察换页和操作延迟。')
    elif total and low is not None and low / total < .10:
        tips.append('可用内存一度不足总量的十分之一。可减少同时运行的项目后复测。')
    if (measure('disk_free_gib','min') is not None and measure('disk_free_gib','min') < 5):
        tips.append('测试卷的剩余空间不足 5 GiB，构建较大项目时请留足临时空间。')
    alert = ('<p class="lh-alert">'+' '.join(map(escape,tips))+'</p>') if tips else ''
    cards = [
        _tile('测试前 CPU 占用', _fmt(before.get('cpu_median'),'%'),
              '较忙时 '+_fmt(before.get('cpu_p95'),'%')+' · 第 95 百分位'),
        _tile('测试中 CPU 占用', value('cpu_pct',unit='%'),
              '峰值 '+value('cpu_pct','max','%')+' · 整台电脑'),
        _tile('内存总量', value('ram_gib',unit=' GiB'),
              mem_hint+' '+value('available_gib','min',' GiB')),
        _tile('测试卷剩余空间', value('disk_free_gib','min',' GiB'),
              '容量 '+value('disk_total_gib',unit=' GiB')),
        _tile('图形设备', str(device.get('gpu') or '未测'), gpu_hint),
        _tile('处理器最高温度', value('cpu_c','max',' ℃'),
              '图形设备最高温度 '+value('gpu_c','max',' ℃')),
    ]
    page_key = 'page' if host=='Windows' else 'swap'
    page_label = '分页' if host=='Windows' else '交换'
    extra = [
        _tile('处理器频率', value('cpu_mhz',unit=' MHz',digits=0),'可读取核心的平均频率'),
        _tile('磁盘读写活动', value('io_mib_s',unit=' MiB/s'),
              '读写峰值 '+value('io_mib_s','max',' MiB/s')),
        _tile('每次磁盘操作用时', value('disk_ms',unit=' ms',digits=2),'各采样时段的平均用时取中位数'),
        _tile(page_label+'写出峰值', value(page_key+'_out_pages_s','max',' 页/秒',0),
              '读入峰值 '+value(page_key+'_in_pages_s','max',' 页/秒',0)),
        _tile('图形设备负载', value('gpu_pct',unit='%'),
              '显存使用峰值 '+value('vram_used_gib','max',' GiB')),
        _tile('主程序内存峰值', value('runner_rss_mib','max',' MiB'),'不含独立的工作进程'),
    ]
    os_note = {
        'Darwin':'macOS 的可用内存为估算值，判断是否紧张应优先看系统压力提示。',
        'Windows':'Windows 的分页可能包含文件映射，不能据此直接认定内存不足。',
        'Linux':'容器或虚拟环境中，监测值可能包含宿主机的其他负载。',
    }.get(host, '')
    return _THEME+f"""
<section id="lb-health" aria-labelledby="lh-head">
<div class="lh-overview"><h2 id="lh-head">测试时，电脑还忙吗？</h2><span class="{chip}">{tag}</span></div>
<p>开始前观察 {_fmt(before.get('seconds'), ' 秒', 0)}，运行中采集了 {_fmt(during.get('sample_count',len(rows)), ' 组', 0)}数据。占用率和速度默认显示中位数。</p>
<div class="lh-cells">{''.join(cards)}</div>{alert}
<details><summary>查看运行曲线、磁盘读写与换页</summary>
<p>CPU 占用随时间的变化 · 从 0% 到 100%</p>{_chart(rows)}
<div class="lh-cells">{''.join(extra)}</div>
<p>{os_note}磁盘读写是整机活动量，含其他程序的影响。系统未提供的读数标为“未测”，温度缺失时无法判定是否过热。</p>
</details></section>"""+PREVIEW
