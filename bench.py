#!/usr/bin/env python3
"""LebotBench 0.1 • cross-platform offline runner. JSON goes to stdout."""
from pathlib import Path
import argparse, contextlib, datetime, hashlib, json, sys, tempfile, time
import browserbench, holdout, systeminfo, workloads
from workloads import Pool, LEVELS, setup, build, Knowledge, check
from systeminfo import busy, info

VERSION='0.1.0'

def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')

def signature():
    h=hashlib.sha256()
    for name in ('bench.py','browserbench.py','holdout.py','systeminfo.py','workloads.py'):
        h.update(name.encode())
        h.update(Path(__file__).with_name(name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()

def log(*parts):
    print(stamp(),*parts,file=sys.stderr,flush=True)

def run(label,rounds,seconds,lanes):
    out=dict(version=VERSION,fingerprint=signature(),label=label,started=stamp(),environment=info(),
             mode='standard' if rounds else 'endurance',rounds=[],warmup=None)
    out['idle_window_busy_pct']=[busy(1) for _ in range(3)]
    log(label,out['environment']['cpu'],'pre-run CPU %',out['idle_window_busy_pct'])
    with tempfile.TemporaryDirectory(prefix='lebot-') as folder:
        root=Path(folder)
        setup(root)
        if rounds:
            kb=Knowledge()
            with Pool(root) as pool, browserbench.BrowserBench() as browser:
                out['environment']['browser']=browser.version
                for j in range(rounds+1):
                    # Rotate/reverse levels, retain EVERY measured run, and always use a warm pool.
                    ordered=list(LEVELS)
                    k=(j//2)%len(ordered)
                    ordered=ordered[k:]+ordered[:k]
                    if j%2:ordered.reverse()
                    row=dict(index=j,background_pct=busy(.6),levels={})
                    for level in ordered:
                        row['levels'][str(level)]=pool.batch(level)
                    row['code_ms']=build(root)
                    row['rag_ms']=kb.run()
                    row['browser_ms']=browser.run()
                    row['holdout']=holdout.measure()
                    if j:out['rounds'].append(row)
                    else:out['warmup']=row
                    log(label,'warm-up' if not j else f'{j}/{rounds}',
                        '1 / 32 tasks/s',*[round(row['levels'][n]['tps']) for n in ('1','32')],
                        'holdout ms',*[round(v) for v in row['holdout'].values()])
        if seconds:
            with Pool(root,lanes) as pool:
                log(label,'paced endurance',seconds,'s',lanes,'agents')
                r=pool.batch(lanes,seconds)
                r.update(lanes=lanes,requested_seconds=seconds,interval_ms=250)
                r['met_slo']=bool(seconds>=600 and r['ok']>=.99*r['scheduled'] and r['p95_ms']<=250
                                   and r['lane_min_ok']>=.99*seconds*4)
                out['endurance']=r
                log(label,'endurance',r)
    out['finished']=stamp()
    out['post_cpu_pct']=busy(1)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label',default='local')
    p.add_argument('--rounds',type=int,default=7,help='0 for standalone endurance')
    p.add_argument('--sustain',type=int,default=0,metavar='SECONDS')
    p.add_argument('--lanes',type=int,choices=LEVELS,default=32)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.rounds<0 or a.sustain<0 or not (a.rounds or a.sustain):p.error('Choose rounds or sustain')
    if sys.version_info<(3,12):p.error('Use Python 3.12 or later, reference = CPython 3.12.10')
    out=run(a.label,a.rounds,a.sustain,a.lanes)
    data=json.dumps(out,ensure_ascii=True,indent=2,allow_nan=False)
    if a.out:
        a.out.parent.mkdir(exist_ok=True,parents=True)
        a.out.write_text(data+'\n',encoding='utf8')
    else: print(data,flush=True)

if __name__=='__main__':main()
