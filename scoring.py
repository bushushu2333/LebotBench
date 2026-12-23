"""Robust summaries for verified standard runs. No calibration against validation tickets."""
import itertools, json, math, random, statistics as st
from pathlib import Path
from workloads import LENGTHS, LEVELS, check
import bench

WEIGHTS={
    'standard':(30,25,20,15,10),
    'server':(65,10,10,10,5),
    'desktop':(10,35,25,15,15),
}
def positive(v):
    return type(v) in (int,float) and math.isfinite(v) and v>0

def verify(d,ref=None):
    check(d['version']==bench.VERSION and d['fingerprint']==bench.signature(),'Workload fingerprint differs')
    check(len(d['idle_window_busy_pct'])==3 and all(0<=x<=100 for x in d['idle_window_busy_pct']),'Invalid CPU measurement')
    check(0<=d['post_cpu_pct']<=100,'Invalid post-test CPU')
    if ref:
        for k in ('implementation','python'):
            check(d['environment'][k]==ref['environment'][k],f'Runtime differs: {k}')
    if d['mode']=='standard':
        check(len(d['rounds'])>=3 and d['warmup'] and d['environment']['browser'],'At least three verified rounds and warm-up required')
        for j,row in enumerate([d['warmup']]+d['rounds']):
            check(row['index']==j and len(row['levels'])==6,'Missing round or load')
            check(0<=row['background_pct']<=100,'Invalid round CPU')
            for l in LEVELS:
                v=row['levels'][str(l)]
                check(v['ok']==v['scheduled']==l*LENGTHS[l] and v['missed']==0,'Incomplete tasks')
                check(v['lane_min_ok']==LENGTHS[l],'Incomplete lane')
                check(all(positive(v[k]) for k in ['seconds','tps','p50_ms','p95_ms','max_ms']),'Invalid timer')
                check(v['max_ms']>=v['p95_ms']>=v['p50_ms'] and math.isclose(v['ok']/v['seconds'],v['tps']),'Invalid timing')
            check(all(positive(row[k]) for k in ('code_ms','rag_ms','browser_ms')),'Invalid module')
            check(all(positive(row['holdout'][k]) for k in ('solo_ms','team_ms')),'Invalid validation')
    else:
        check(d['mode']=='endurance' and not d['rounds'] and 'endurance' in d,'Unexpected mode')
    if 'endurance' in d:
        v=d['endurance']
        n=v['requested_seconds']*4
        check(v['lanes'] in LEVELS and type(n)==int and n>0,'Endurance definition')
        check(all(type(v[k])==int and v[k]>=0 for k in ('ok','scheduled','missed','over250','lane_min_ok')),'Endurance counts')
        check(v['over250']<=v['ok'] and max(0,n-v['missed'])<=v['lane_min_ok']<=min(n,v['ok']//v['lanes']),'Endurance lane count')
        check(all(positive(v[k]) for k in ('seconds','p50_ms','p95_ms','max_ms','tps')) and math.isclose(v['tps'],v['ok']/v['seconds']),'Endurance rate')
        check(v['interval_ms']==250 and v['scheduled']==n*v['lanes']==v['ok']+v['missed'],'Endurance count')
        check(v['seconds']>=v['requested_seconds'] and 0<v['p50_ms']<=v['p95_ms']<=v['max_ms'],'Endurance timing')
        check(v['met_slo']==(n>=2400 and v['ok']>=.99*v['scheduled'] and v['p95_ms']<=250 and v['lane_min_ok']>=.99*n),'Endurance pass')
    return d

def read(path,ref=None):
    return verify(json.loads(Path(path).read_text(encoding='utf8')),ref)

def vector(r):
    return (st.geometric_mean(r['levels'][str(k)]['tps'] for k in LEVELS[1:]),
            r['levels']['1']['tps'],1000/r['code_ms'],1000/r['rag_ms'],1000/r['browser_ms'])

def center(rows):
    return tuple(map(st.median,zip(*rows)))

def ratios(row,base):
    return [x/y for x,y in zip(row,base)]

def score(row,base,profile='standard'):
    return 1e6*math.exp(math.fsum(w*.01*math.log(r) for r,w in zip(ratios(row,base),WEIGHTS[profile])))

def cv(v):
    return st.stdev(v)/st.mean(v)*100

def resample(vectors,rng):
    return center(rng.choices(vectors,k=len(vectors)))

def interval(rows,ref,trials=3000):
    # Two separate runs, independent whole-round draws. Never break intra-round covariance.
    rng=random.Random(20261222)
    v=sorted(score(resample(rows,rng),resample(ref,rng)) for _ in range(trials))
    return [round(v[int(trials*.025)]),round(v[int(trials*.975)-1])]

def background(d):
    return st.median(d['idle_window_busy_pct'])

def quiet(d):
    return (max(d['idle_window_busy_pct'])<=15 and len(d['rounds'])>=7
            and st.median(r['background_pct'] for r in d['rounds'])<=20 and d['post_cpu_pct']<=25)

def metrics(data,reference,retest=None,endurance=None):
    rows=data['rounds']
    vec=list(map(vector,rows))
    ref=list(map(vector,reference['rounds']))
    a,b=center(vec),center(ref)
    scores=[score(v,b) for v in vec]
    is_ref=data==reference
    estimate=score(a,b)
    out=dict(label=data['label'],env=data['environment'],started=data['started'],finished=data['finished'],
             baseline=is_ref,quiet=quiet(data),cpu=background(data),cpu_trace=data['idle_window_busy_pct'],
             cpu_rounds=[r['background_pct'] for r in rows],post_cpu=data['post_cpu_pct'],
             n=len(rows),vectors=vec,raw_scores=list(map(round,scores)),cv=cv(scores),
             score=round(estimate),profiles={k:round(score(a,b,k)) for k in WEIGHTS},
             band=None if is_ref else interval(vec,ref),
             components=ratios(a,b),component_cv=[cv(x) for x in zip(*vec)],
             rates=a,levels=[],checks=sum(s['ok'] for r in rows for s in r['levels'].values()))
    for k in LEVELS:
        values=[r['levels'][str(k)] for r in rows]
        q={f:st.median(v[f] for v in values) for f in ['tps','p50_ms','p95_ms','rss_mib']}
        q.update(lanes=k,cv=cv([v['tps'] for v in values]))
        out['levels'].append(q)
    for k in ('solo_ms','team_ms'):
        v=[r['holdout'][k] for r in rows]
        out[k]=st.median(v)
        out[k+'_cv']=cv(v)
    if retest:
        for k in ('cpu','model','os','logical','browser'):
            check(data['environment'][k]==retest['environment'][k],'Different machine/software in retest')
        v2=list(map(vector,retest['rounds']))
        est2=score(center(v2),b)
        out['retest']=dict(score=round(est2),change=100*(est2/estimate-1),cpu=background(retest),
            cv=cv([score(v,b) for v in v2]),started=retest['started'],n=len(v2),
            raw_scores=[round(score(v,b)) for v in v2],levels=[st.median(r['levels'][str(k)]['tps'] for r in retest['rounds']) for k in LEVELS],
            solo_ms=st.median(r['holdout']['solo_ms'] for r in retest['rounds']),
            team_ms=st.median(r['holdout']['team_ms'] for r in retest['rounds']))
    if endurance:
        for k in ('cpu','model','os','logical'):
            check(data['environment'][k]==endurance['environment'][k],'Different endurance machine')
        out['sustain']=dict(endurance['endurance'],started=endurance['started'],cpu=background(endurance))
    return out

def concordance(machines,key):
    pairs=list(itertools.combinations(machines,2))
    same=sum((x['score']-y['score'])*(y[key]-x[key])>0 for x,y in pairs)
    tied=sum(x['score']==y['score'] or x[key]==y[key] for x,y in pairs)
    return {'same':same,'total':len(pairs),'ties':tied}
