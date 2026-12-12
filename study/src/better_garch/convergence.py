"""Independent scrambles, warm runtime and a high-budget numerical comparator."""
import csv
import platform
from pathlib import Path
from time import perf_counter_ns
import numpy as np
from threadpoolctl import threadpool_limits

from .cli import save
from .components import parent_dynamics, VarianceComponents, component_vector
from .component_api import load_components
from .engine import array, Engine
from .progress import Progress
from .stratified import Stratified
from .study import unconditional

SEEDS=(107,277,1373,2003,3541,6421,9377,14009,21433,31873,42641,54059)
BUDGETS=(256,1024,4096,16384)
REF=131072
REFSEEDS=tuple(68000+37*i for i in range(8))


def scenarios():
    dyn=parent_dynamics()
    spec=VarianceComponents(**load_components()['chosen'])
    h=unconditional(dyn.physical)
    for label,f,s,r,prob,scale in [('normal',1,1,0,.035,1.),('stress',3,1.4,.35,.09,2.25)]:
        a=component_vector(dyn,spec,h*f,h*s,r)
        a[13]=prob
        a[15]=scale
        for t in (2,3,5):
            yield label,t,a


def write_table(path, rows):
    with Path(path).open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def convergence(out,backend='cpu',quiet=False):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    k=array([.93,.95,.97,.98,.99,1.])
    fwd=40000.
    rows=[]; raw=[]; exact=[]
    with Engine(backend) as vanilla, Stratified(backend) as smooth, threadpool_limits(1):
        bar=Progress('Fixed-state convergence and latency',6*(1+2*len(BUDGETS)),not quiet,'cases')
        for label,t,a in scenarios():
            def sample(e,n,s):
                return e._price(a,t,k,n,s)*fwd
            # Two independent reference estimators. The reported reference uses
            # only stratified high-budget draws, never any test scramble.
            ref=np.stack([sample(smooth,REF,s) for s in REFSEEDS])
            check=np.stack([sample(vanilla,REF,s+100000) for s in REFSEEDS])
            truth=ref.mean(axis=0)
            err=ref.std(axis=0,ddof=1)/np.sqrt(len(ref))
            for strike,m,sd,other in zip(k,truth,err,check.mean(axis=0)):
                exact.append(dict(case=label,steps=t,k=strike,mean=m,se=sd,ordinary=other))
            bar.update(len(rows)+len(exact)//len(k),f'{t}d reference')
            for n in BUDGETS:
                for key,engine in [('ordinary',vanilla),('stratified',smooth)]:
                    prices=[];elapsed=[]
                    for s in SEEDS:
                        sample(engine,n,s)
                        start=perf_counter_ns()
                        for _ in range(3):
                            v=sample(engine,n,s)
                        ms=(perf_counter_ns()-start)/3e6
                        elapsed.append(ms)
                        prices.append(v)
                        raw.append(dict(case=label,steps=t,rule=key,paths=n,seed=s,ms=ms,
                                        **{str(x):y for x,y in zip(k,v)}))
                    mat=np.array(prices)
                    rows.append(dict(case=label,steps=t,rule=key,paths=n,seeds=len(SEEDS),
                         rmse=np.mean((mat-truth)**2)**.5,
                         rms_seed_sd=np.mean(mat.var(axis=0,ddof=1))**.5,
                         bias_rms=np.mean((mat.mean(axis=0)-truth)**2)**.5,
                         median_ms=np.median(elapsed),p90_ms=np.quantile(elapsed,.9)))
                    bar.update(len(rows)+len(exact)//len(k),f'{label} {t}d {n} {key}')
        summary=[]
        for n in BUDGETS:
            for key in ('ordinary','stratified'):
                selected=[r for r in rows if r['rule']==key and r['paths']==n]
                summary.append(dict(paths=n,rule=key,rmse=float(np.mean([r['rmse']**2 for r in selected])**.5),
                    rms_seed_sd=float(np.mean([r['rms_seed_sd']**2 for r in selected])**.5),
                    median_ms=float(np.median([r['ms'] for r in raw if r['rule']==key and r['paths']==n]))))
        info=dict(backend=vanilla.name,host=platform.platform(),cpu=platform.processor(),
                  reference_n=REF,reference_seeds=REFSEEDS,test_seeds=SEEDS,forward=fwd,
                  reference_rms_se=float(np.mean([r['se']**2 for r in exact])**.5),
                  reference_gap_rms=float(np.mean([(r['mean']-r['ordinary'])**2 for r in exact])**.5),
                  summary=summary)
        for label,table in [('numerics',rows),('measurements',raw),('reference',exact)]:
            write_table(out/(label+'.csv'),table)
        save(out/'convergence.json',info)
        return info
