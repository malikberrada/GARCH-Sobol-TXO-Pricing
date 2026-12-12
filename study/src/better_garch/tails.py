"""Estimation on development strikes only. No access to 2026 loss labels."""
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context

import numpy as np
from threadpoolctl import threadpool_limits

from .accuracy import frozen
from .books import ROOT
from .component_api import calibrated, load_components, raw_price, state_stream
from .components import VarianceComponents, parent_dynamics
from .engine import array
from .market import Market
from .progress import Progress
from .stratified import Stratified
from .study import unconditional

SCALES = (.75, 1., 1.50, 2.25, 3.25, 4.50)
FAMILIES = ('OneSpeed', 'TwoSpeed')
SELECTION = (32443, 55103)
BUDGET = dict(state_paths=256, fit_paths=256, surface_paths=1024, eval_paths=4096)
BAR_H = unconditional(parent_dynamics().physical)


def regime(a):
    # Predetermined reference. One-speed analogue has the same number of leaves.
    return int(a[16] > a[17]) if len(a)==21 else int(a[5] > BAR_H)


def local_with_scale(engine, c, a, name, num, parent, control, scale):
    b=a.copy()
    b[15]=scale
    _, local, flex = calibrated(engine,b,c,name,num,parent,control)
    return local,flex


def _panel(job):
    backend,root,name,mask,seed,quiet=job
    parent=frozen()
    control=load_components()
    num=dict(BUDGET,seed=seed)
    spec=VarianceComponents(**control['chosen'])
    out=[]
    with threadpool_limits(1), Stratified(backend) as engine:
        market=Market(engine,root,end='2026-01-01',fold=mask,quiet=True)
        state=state_stream(engine,market,name,spec,num,parent,'2026-01-01')
        bar=Progress(f'2025 scale | {name}, {mask}, {seed}',sum(d>='2025-01-01' for d in market.days),not quiet,'dates')
        count=0
        for day,a in state:
            if day<'2025-01-01':continue
            for c in market.daily[day]:
                if not len(c.targets):continue
                k=array(c.targets.strike/c.forward)
                pred=[]
                for scale in SCALES:
                    local,_=local_with_scale(engine,c,a,name,num,parent,control,scale)
                    pred.append(raw_price(engine,c,local,num,k))
                error=np.array(pred).T-c.targets.mid[:,None]
                out.extend([day,c.steps,regime(a),*e] for e in error)
            count+=1
            bar.update(count,day)
    return out


def select(rows):
    # Split the loss by half-year. Adjust for unbalanced contract counts,
    # and penalize the worse half and additional complexity. Fixed ex ante.
    d=np.array([r[0] for r in rows])
    t=np.asarray([r[1] for r in rows])
    g=np.asarray([r[2] for r in rows])
    e=np.asarray([r[3:] for r in rows])
    if not np.isfinite(e).all() or max(d)>='2026':raise ValueError('Development set violation')
    result={}
    for one,key in ((True,'1'),(False,'2-5')):
        use=(t==1)==one
        sections=[use,use&(d<'2025-07'),use&(d>='2025-07')]
        def loss(pair):
            v=e[np.arange(len(e)),np.where(g==0,pair[0],pair[1])]
            ratios=[np.sqrt(np.mean(v[sl]**2)/np.mean(e[sl,1]**2)) for sl in sections]
            return float(.7*ratios[0]+.3*max(ratios[1:])+.0025*(pair[0]!=pair[1]))
        table=sorted((loss((i,j)),i,j) for i in range(len(SCALES)) for j in range(len(SCALES)))
        best,i,j=table[0]
        best_flat,only,_=min(r for r in table if r[1]==r[2])
        result[key]=dict(scales=[SCALES[i],SCALES[j]],constant=SCALES[only],
                   risk=best,constant_risk=best_flat,n_by_state=np.bincount(g[use],minlength=2).tolist(),
                   scores=[[i,j,v] for v,i,j in table])
    return result


def train(backend='cpu',root=ROOT,workers=4,quiet=False):
    jobs=[(backend,root,name,fold,seed,quiet) for name in FAMILIES
          for fold in (2,3) for seed in SELECTION]
    bar=Progress('2025 | two development masks, two scrambles',len(jobs),not quiet,'fits')
    store={}
    if workers==1:
        for i,job in enumerate(jobs,1):
            store[job]=_panel(job)
            bar.update(i,str(job[2:]),force=True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as p:
            todo={p.submit(_panel,j):j for j in jobs}
            for i,f in enumerate(as_completed(todo),1):
                store[todo[f]]=f.result()
                bar.update(i,str(todo[f][2:]),force=True)
    return {'version':'0.5.0','train_through':'2025-12-31','masks':[2,3],'seeds':list(SELECTION),
            'budget':BUDGET,'scale_grid':list(SCALES),
            'fitted':{n:select([r for job in jobs if job[2]==n for r in store[job]]) for n in FAMILIES}}
