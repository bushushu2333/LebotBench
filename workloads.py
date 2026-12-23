"""Fixed offline work. All code executed below comes from this module."""
import json, os, time, re, math, zlib, statistics
from pathlib import Path
from multiprocessing import get_context
from systeminfo import rss_mib
from time import perf_counter as clock

LEVELS=(1,2,4,8,16,32)
# One fixed batch per lane. No adaptive stopping in scored mode.
LENGTHS={1:160,2:96,4:96,8:64,16:48,32:32}
def check(ok,detail):
    if not ok:
        raise ValueError(detail)

def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1]

def module(i):
    return ''.join(f'def rule_{i}_{k}(n):\n    """Region {i}, item {k}. Compute order total."""\n    return (n * {k+3} + {i}) % 997\n' for k in range(24)).encode()

def setup(root):
    repo=root/'src'
    repo.mkdir()
    for i in range(192):
        (repo/f'unit_{i:03}.py').write_bytes(module(i))

def build(root):
    files=sorted((root/'src').glob('*.py'))
    start=clock()
    found=[]
    for rep in range(3):
        for i,p in enumerate(files):
            source=p.read_bytes()
            if b'def rule_116_17(' in source: found.append(i)
            ns={}
            exec(compile(source,'unit.py','exec',dont_inherit=True),ns)
            for k in range(24):
                fn=ns[f'rule_{i}_{k}']
                for n in (0,1,12,205,750,999,2026,9999):
                    check(fn(n)==(n*(k+3)+i)%997,'build test')
    check(found==[116]*3 and len(files)==192,'code search')
    return (clock()-start)*1000

def vector(i):
    x=(i+1)*1009
    out=[]
    for _ in range(64):
        x=(1664525*x+1013904223)&0xffffffff
        out.append(1 if x&0x80000000 else -1)
    return tuple(out)

class Knowledge:
    def __init__(self):
        self.vectors=[vector(i) for i in range(1024)]
        self.docs=json.dumps([{'id':i,'body':('工程项目 issue %04d document / '%i)*6} for i in range(1024)],ensure_ascii=False).encode()
        self.q=[i*43%1024 for i in range(64)]
    def run(self):
        start=clock()
        docs=json.loads(self.docs)
        for i in self.q:
            q=vector(i)
            q=q[:-2]+(-q[-2],-q[-1])
            scores=[sum(a*b for a,b in zip(q,row)) for row in self.vectors]
            top=sorted(range(len(scores)),key=scores.__getitem__,reverse=True)[:5]
            text=''.join(docs[j]['body'] for j in top)
            check(top[0]==i and scores[i]==60 and f'issue {i:04}' in text,'retrieval')
        return (clock()-start)*1000

# In-process replay with zero model delay. No external model, online calls or real files.
def replay(seq):
    return json.dumps({'id':seq,'tool_calls':[
        {'tool':'retrieve','term':'task-%03d'%(seq%128)},
        {'tool':'patch','symbol':f'rule_{seq%16}_7'},
        {'tool':'test','count':128},
        {'tool':'save','state':'ok'}]})

class Agent:
    def __init__(self,folder,lane):
        self.files=[folder/'src'/f'unit_{i:03}.py' for i in range(16)]
        self.path=folder/f'lane{lane}.json'
        self.history=[{'role':'tool','row':i,'text':('task-%03d log %04d inventory routing. '%(i%128,i))*4} for i in range(2048)]
        self.context=json.dumps(self.history).encode()
        self.responses=[replay(i) for i in range(128)]
    def step(self,seq):
        i=seq%128
        msg=json.loads(self.responses[i])
        calls=msg['tool_calls']
        check(msg['id']==i and [v['tool'] for v in calls]==['retrieve','patch','test','save'],'plan')
        ctx=json.loads(self.context)
        hits=[d for d in ctx if calls[0]['term'] in d['text']]
        check([h['row'] for h in hits]==list(range(i,2048,128)),'context')
        key=calls[1]['symbol']
        candidates=[src for p in self.files if (b'def '+key.encode()+b'(') in (src:=p.read_bytes())]
        check(len(candidates)==1,'search')
        src=candidates[0].replace(b'n * 10 +',b'n * 11 +')
        ns={}
        exec(compile(src,'patch.py','exec',dont_inherit=True),ns)
        totals=[ns[key](j) for j in range(calls[2]['count'])]
        check(totals==[(j*11+i%16)%997 for j in range(128)],'patch')
        record=dict(id=seq,hits=hits,totals=totals,status=calls[-1]['state'])
        data=json.dumps(record).encode()
        self.path.write_bytes(data)
        check(json.loads(self.path.read_bytes())==record and record['status']=='ok','IO')

def worker(pipe,folder,lane):
    try:
        agent=Agent(folder,lane)
        agent.step(lane)
        pipe.send('ready')
        while True:
            order=pipe.recv()
            if order is None: return
            n,start,interval=order
            times=[]
            misses=0
            t0=clock()
            for j in range(n):
                if interval:
                    planned=start+interval*j
                    if planned>clock():time.sleep(max(0,planned-clock()))
                    if clock()-planned>=interval:
                        misses+=1
                        continue
                t=clock()
                agent.step(j)
                times.append((clock()-(planned if interval else t))*1000)
            pipe.send((t0,clock(),times,misses,rss_mib()))
    except EOFError: pass
    except BaseException as ex:
        pipe.send(repr(ex))
    finally:pipe.close()

def receive(pipe,timeout):
    if not pipe.poll(timeout): raise TimeoutError('agent response timeout')
    return pipe.recv()

class Pool:
    def __init__(self,folder,lanes=32):
        self.conns=[]
        self.procs=[]
        self.folder=folder
        self.lanes=lanes
    def __enter__(self):
        ctx=get_context('spawn')
        try:
            for i in range(self.lanes):
                a,b=ctx.Pipe()
                p=ctx.Process(target=worker,args=(b,self.folder,i),daemon=True)
                p.start()
                b.close()
                self.conns.append(a)
                self.procs.append(p)
            for c in self.conns:
                msg=receive(c,90)
                check(msg=='ready',str(msg))
            return self
        except BaseException:
            self.__exit__()
            raise
    def __exit__(self,*ex):
        for c in self.conns:
            try:c.send(None)
            except OSError: pass
            c.close()
        for p in self.procs:
            p.join(1)
            if p.is_alive():p.terminate();p.join(3)
    def batch(self,level,seconds=0):
        interval=.25 if seconds else 0.
        n=int(seconds/interval) if seconds else LENGTHS[level]
        check(0<level<=len(self.conns),'lanes')
        start=clock()+(.5 if seconds else 0)
        for c in self.conns[:level]: c.send((n,start,interval))
        replies=[receive(c,seconds+90) for c in self.conns[:level]]
        for r in replies:check(isinstance(r,tuple),str(r)[:250])
        elapsed=max(r[1] for r in replies)-start
        if seconds:
            time.sleep(max(0,start+seconds-clock()))
            elapsed=max(elapsed,seconds)
        times=[v for r in replies for v in r[2]]
        missed=sum(r[3] for r in replies)
        check(len(times)+missed==level*n and bool(times),'task count')
        return dict(scheduled=n*level,ok=len(times),missed=missed,seconds=elapsed,
                    tps=len(times)/elapsed,p50_ms=statistics.median(times),p95_ms=p95(times),
                    max_ms=max(times),over250=sum(v>250 for v in times),
                    rss_mib=sum(r[4] or 0 for r in replies),lane_min_ok=min(len(r[2]) for r in replies))
