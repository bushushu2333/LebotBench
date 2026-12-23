"""Read-only environment sampling. No identifiers or application data are exported."""
import ctypes as c
import os, platform, sys, subprocess, time, shutil
from pathlib import Path

OS = platform.system()

def cmd(*args):
    try:
        return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=8).decode('utf8','replace').strip()
    except Exception:
        return ''

def cpu_ticks():
    if OS == 'Darwin':
        lib = c.CDLL('/usr/lib/libSystem.B.dylib')
        buf = (c.c_uint * 4)()
        n = c.c_uint(4)
        if lib.host_statistics(lib.mach_host_self(), 3, buf, c.byref(n)):
            raise RuntimeError('host_statistics')
        return sum(buf), buf[2]
    if OS == 'Windows':
        idle, kernel, user = c.c_ulonglong(), c.c_ulonglong(), c.c_ulonglong()
        if not c.windll.kernel32.GetSystemTimes(c.byref(idle),c.byref(kernel),c.byref(user)):
            raise RuntimeError('GetSystemTimes')
        return kernel.value + user.value, idle.value
    ticks = list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return sum(ticks), ticks[3] + ticks[4]

def busy(t=1.0):
    a,b = cpu_ticks()
    time.sleep(t)
    x,y = cpu_ticks()
    return round(100*(1-(y-b)/max(x-a,1)),1)

def rss_mib():
    if OS == 'Windows':
        class Stats(c.Structure):
            _fields_=[('cb',c.c_ulong),('faults',c.c_ulong)]+[(k,c.c_size_t) for k in 'peak rss a b d e f g'.split()]
        a=Stats()
        a.cb=c.sizeof(a)
        h=c.windll.kernel32.GetCurrentProcess()
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(h), c.byref(a), a.cb):
            return None
        return round(a.rss/1048576,2)
    if OS=='Linux':
        return round(int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')/1048576,2)
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576,2)

def info():
    model, cpu, ram, power, swap = '',platform.processor(),0,'unknown',''
    if OS=='Darwin':
        model=cmd('sysctl','-n','hw.model')
        cpu=cmd('sysctl','-n','machdep.cpu.brand_string')
        ram=int(cmd('sysctl','-n','hw.memsize'))
        power=cmd('pmset','-g','batt').split('\n')[0]
        swap=cmd('sysctl','-n','vm.swapusage')
        ver=platform.mac_ver()[0]
    elif OS=='Windows':
        import winreg
        def val(root,name):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,root) as k:
                    return winreg.QueryValueEx(k,name)[0].strip()
            except OSError:
                return ''
        cpu=val(r'HARDWARE\DESCRIPTION\System\CentralProcessor\0','ProcessorNameString')
        model=val(r'HARDWARE\DESCRIPTION\System\BIOS','SystemProductName')
        buf=(c.c_ulonglong*8)()
        buf[0]=64
        if c.windll.kernel32.GlobalMemoryStatusEx(buf):
            ram=buf[1]
        power=cmd('powercfg','/getactivescheme')
        ver=platform.version()
    else:
        osrel=platform.freedesktop_os_release()
        ver=osrel.get('PRETTY_NAME',platform.release())
        name=Path('/sys/devices/virtual/dmi/id/product_name')
        if name.exists(): model=name.read_text().strip()
        cpu=next((x.partition(':')[2].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),model or platform.machine())
        m={l.split(':')[0]:int(l.split()[1])*1024 for l in Path('/proc/meminfo').read_text().splitlines()}
        ram=m['MemTotal']
        swap=round((m['SwapTotal']-m['SwapFree'])/2**30,2)
        gov=Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor')
        if gov.exists(): power=gov.read_text().strip()
    return dict(os=OS,version=ver,arch=platform.machine(),cpu=cpu,model=model,logical=os.cpu_count(),
                ram_gib=round(ram/2**30,2),power=power,swap=swap,python=platform.python_version(),
                implementation=platform.python_implementation())
