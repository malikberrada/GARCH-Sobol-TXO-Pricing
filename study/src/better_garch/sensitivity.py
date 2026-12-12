"""Cross the same four randomized scrambles with two path budgets."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
import numpy as np

from .acquire import write_csv
from .books import ROOT
from .convergence import write_table
from .experiment import LABELS,market_worker,parameters
from .progress import Progress
from .surface_api import PRECISION

SCRAMBLES=(7841,1069,15217,45053)
CHECKS=('OneSpeed','TwoSpeed','Collapsed','HT','HN')


def sensitivity(out,backend='cpu',workers=5,quiet=False):
    path=Path(out)
    path.mkdir(parents=True,exist_ok=True)
    fit=parameters()
    jobs=[(p,s,n) for p in ('reference','high') for s in SCRAMBLES for n in CHECKS]
    bar=Progress('Factorial sensitivity of recalibrated prices',len(jobs),not quiet,'model runs')
    def args(p,s,n):
        return (n,backend,ROOT,'primary',dict(PRECISION[p],seed=s),fit,True,quiet)
    results={}
    if workers==1:
        for j,job in enumerate(jobs,1):
            results[job]=market_worker(*args(*job))
            bar.update(j,str(job),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            todo={pool.submit(market_worker,*args(*job)):job for job in jobs}
            for j,r in enumerate(as_completed(todo),1):
                results[todo[r]]=r.result()
                bar.update(j,str(todo[r]),True)
    labels=results[jobs[0]][0]
    if any(r[0]!=labels for r in results.values()) or len(labels)!=3377:
        raise ValueError('Unexpected sensitivity population')
    obs=np.array([.5*(row[-1]+row[-2]) for row in labels])
    table=[]
    for p in ('reference','high'):
        sets=[]
        for s in SCRAMBLES:
            m=np.column_stack([results[p,s,n][1] for n in CHECKS])
            sets.append(m)
            write_csv(path/f'{p}_{s}.csv.gz',[*LABELS,*CHECKS],
                      ([*row,*val] for row,val in zip(labels,m)))
        for s,m in zip([*SCRAMBLES,'average_price'],[*sets,np.mean(sets,axis=0)]):
            score=dict(zip(CHECKS,np.sqrt(np.mean((m-obs[:,None])**2,axis=0))))
            table.append(dict(precision=p,seed=s,quotes=len(labels),**score,
                **{'gain_vs_'+n:100*(1-score['TwoSpeed']/score[n]) for n in CHECKS if n!='TwoSpeed'}))
    write_table(path/'market_seeds.csv',table)
    return table
