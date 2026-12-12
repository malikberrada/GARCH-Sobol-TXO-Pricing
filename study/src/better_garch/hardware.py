"""Synchronized matched timings on a single host. No silent CUDA fallback."""
from contextlib import ExitStack
from pathlib import Path
import platform
from time import perf_counter_ns
import numpy as np
from threadpoolctl import threadpool_limits

from .cli import save
from .convergence import BUDGETS,SEEDS,scenarios,write_table
from .engine import array
from .progress import Progress
from .stratified import Stratified
from .validation5 import check5


def latency(out,backend='both',quiet=False):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    modes=['cpu','cuda'] if backend=='both' else [backend]
    checks=[check5(b) for b in modes]
    samples=[];summary=[]
    k=array([.93,.95,.97,.98,.99,1.])
    with ExitStack() as stack:
        stack.enter_context(threadpool_limits(1))
        engines={b:stack.enter_context(Stratified(b)) for b in modes}
        bar=Progress('Warm latency by matched scenario',6*len(BUDGETS),not quiet,'batches')
        for label,t,a in scenarios():
            for n in BUDGETS:
                for j,seed in enumerate(SEEDS):
                    row=dict(scenario=label,steps=t,paths=n,seed=seed)
                    # Block alternation limits bias from cache or clock drift.
                    for b in (modes if j%2==0 else modes[::-1]):
                        e=engines[b]
                        e._price(a,t,k,n,seed)
                        start=perf_counter_ns()
                        for _ in range(5):
                            v=e._price(a,t,k,n,seed)
                        # GPU.price copies device -> host synchronously before return.
                        row[b+'_ms']=(perf_counter_ns()-start)/5.e6
                        if b=='cpu':cpu=v
                        else:gpu=v
                    if backend=='both':
                        row['max_delta_points']=float(np.max(abs(cpu-gpu))*40000)
                        np.testing.assert_allclose(cpu,gpu,rtol=1.e-10,atol=1.e-11)
                    samples.append(row)
                bar.update(len(samples)//len(SEEDS),str(n))
        for n in BUDGETS:
            use=[s for s in samples if s['paths']==n]
            row={'paths':n,'cases':len(use)}
            for b in modes:
                v=[r[b+'_ms'] for r in use]
                row[b+'_p50_ms']=float(np.median(v));row[b+'_p90_ms']=float(np.quantile(v,.90))
            if backend=='both':
                row['cpu_over_gpu']=row['cpu_p50_ms']/row['cuda_p50_ms']
                row['max_delta_points']=max(r['max_delta_points'] for r in use)
            summary.append(row)
        info={'version':'0.5.0','cpu':platform.processor() or platform.machine(),
              'platform':platform.platform(),'engines':{k:e.name for k,e in engines.items()},
              'timing':'mean over 5 warm calls per cell, per-call wall time including transfers',
              'checks':checks,'summary':summary}
    write_table(out/'latency.csv',samples)
    save(out/'hardware.json',info)
    return info
