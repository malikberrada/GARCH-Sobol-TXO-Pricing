"""Compute the structural conditional prices before a common residual smoother."""
from dataclasses import replace
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from multiprocessing import get_context
import numpy as np
from threadpoolctl import threadpool_limits
from .books import ROOT
from .market import Market,observations
from .component_api import load_components,initial_states
from .components import VarianceComponents
from .accuracy import frozen
from .density import strike_grid
from .experiment import prepare_states
from .tails import local_with_scale
from .progress import Progress
from .surface_api import PRECISION
from .stratified import Stratified
from .engine import array

BASE=('HN','HT','OneSpeed','TwoSpeed','Collapsed')
BUDGET={'fit_paths':128,'state_paths':128,'eval_paths':1024,'seed':32443}

def knots(c):
    # All integer multiples of 25 in the core, independent of test-quote availability.
    F=c.forward
    k=np.r_[0.,.50,.70,.80,.85,.87,.89,.90,.91,.92,
            np.arange(np.ceil(.92*F/25)*25,1.027*F,25)/F,1.03,1.05,1.08,1.15,1.4,3.,
            c.anchors.strike/F,c.wide.strike/F,c.parity.strike/F]
    return array(np.unique(np.round(k,11)))

def books(e,mask,root=ROOT,start=None,stop=None):
    train=mask is not None
    start=start or ('2024-01-01' if train else '2026-01-01')
    stop=stop or ('2026-01-01' if train else '2026-12-11')
    m=Market(e,root,end=stop,fold=mask,quiet=True,development_end=stop if train else "2026-01-01")
    return m,[c for d in m.days if start<=d<stop for c in m.daily[d] if len(c.targets)],stop

def structural(e,c,hist,model,budget,prior,ctrl):
    a=initial_states({n:x[c.day] for n,x in hist.items()},model,ctrl)[1]
    v=replace(c,targets=observations([]))
    local,_=local_with_scale(e,v,a,model,budget,prior,ctrl,1.5 if model not in ('HN','HT') else 1.)
    g=knots(v)
    raw=e.martingale_put(local,c.steps,g[1:-1],budget['eval_paths'],budget['seed'])
    return e.convex_put(g,np.r_[0.,raw,2.])

def job(args):
    dest,backend,mask,name,quiet,root,start,stop,budget=args
    ctrl=load_components();spec=VarianceComponents(**ctrl['chosen']);prior=frozen()
    key=(str(mask) if mask is not None else 'test')+'_'+name
    with threadpool_limits(1),Stratified(backend) as e:
        m,cs,stop=books(e,mask,root,start,stop)
        p=Progress('GARCH | '+key,len(cs),not quiet,'books')
        history=prepare_states(e,m,spec,budget,prior,name,stop)
        data={}
        for i,c in enumerate(cs,1):
            data[c.day+'_'+c.series]=structural(e,c,history,name,budget,prior,ctrl)
            p.update(i,c.day)
        np.savez_compressed(Path(dest)/(key+'.npz'),**data)
    return key

def build_curves(dest,backend='cpu',workers=6,quiet=False,root=ROOT,masks=(0,1,2,3,None),start=None,stop=None,models=BASE,num=None):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    args=[(dest,backend,m,n,quiet,root,start,stop,num or (PRECISION['high'] if m is None else BUDGET))
          for m in masks for n in models]
    pg=Progress('Matched structural guides',len(args),not quiet,'fits')
    if workers<=1:
        for i,arg in enumerate(args,1):pg.update(i,job(arg),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            for i,r in enumerate(as_completed([pool.submit(job,arg) for arg in args]),1):pg.update(i,r.result(),True)
