"""Equal-budget rate selection and ablations at a fixed aggregate state."""
from dataclasses import replace
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from multiprocessing import get_context
from threadpoolctl import threadpool_limits
import numpy as np
from .curves6 import books,knots
from .component_api import load_components,collapse
from .rate_search import rate_path,BASE
from .tails import local_with_scale
from .accuracy import frozen
from .market import observations
from .progress import Progress
from .stratified import Stratified
from .surface_api import PRECISION
from .books import ROOT

# Same count of effective persistences including the original parent and the single-speed optimum.
GRID=(.82,.88,.915,.935,BASE,.965,.975,.989)
NAMES=('One','Two','Collapse')
SEEDS=(7841,1069)

def task(job):
    rho,name,seed,folder,bk,quiet,root,start,stop,precision=job
    t=Path(folder)/f'{name}_{GRID.index(rho)}_{seed}.npz'
    b=dict(PRECISION[precision],seed=seed)
    ctrl=load_components();p=frozen()
    with Stratified(bk) as e,threadpool_limits(1):
        m,cs,end=books(e,None,root,start,stop)
        pg=Progress(f'{name} {rho:.4f} | {seed}',len(cs),not quiet,'books')
        hist=dict(rate_path(e,m,'one' if name=='One' else 'two',rho,b))
        out={}
        for i,c in enumerate(cs,1):
            a=hist[c.day]
            if name=='Collapse':a=collapse(a)
            v=replace(c,targets=observations([]))
            n='OneSpeed' if name=='One' else 'TwoSpeed' if name=='Two' else 'Collapsed'
            local,_=local_with_scale(e,v,a,n,b,p,ctrl,1.5)
            g=knots(c)
            raw=e.martingale_put(local,c.steps,g[1:-1],b['eval_paths'],b['seed'])
            out[c.day+'_'+c.series]=e.convex_put(g,np.r_[0.,raw,2.])
            pg.update(i,c.day)
        np.savez_compressed(t,**out)
    return str(t.name)

def ratebank(out,backend='cpu',workers=6,quiet=False,root=ROOT,start=None,stop=None,seeds=SEEDS,precision='high'):
    Path(out).mkdir(exist_ok=True,parents=True)
    jobs=[(r,n,s,out,backend,quiet,root,start,stop,precision) for s in seeds for r in GRID for n in NAMES]
    pg=Progress('Matched variance transitions',len(jobs),not quiet,'models')
    if workers<=1:
        for i,j in enumerate(jobs,1):pg.update(i,task(j),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            for i,j in enumerate(as_completed([pool.submit(task,j) for j in jobs]),1):pg.update(i,j.result(),True)
