"""Rotate four additional strike masks. Collapse after calibration to isolate transition."""
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor,as_completed
from multiprocessing import get_context
from pathlib import Path
from threadpoolctl import threadpool_limits
import numpy as np
from .curves6 import books,BASE,knots
from .pricing6 import at,smile,combine,price_inputs
from .component_api import collapse,load_components,_family
from .surface_api import PRECISION,conditioned,load_surface
from .accuracy import frozen
from .tails import local_with_scale
from .experiment import prepare_states
from .components import VarianceComponents
from .market import observations
from .books import ROOT
from .stratified import Stratified
from .learn6 import read_fit
from .progress import Progress
from .acquire import write_csv
from .trial6 import META

NAMES=(*BASE,'AfterFit')
START='2026-01-01'
STOP='2026-12-01'

def after_fit(e,c,hist,num,prior,ctrl,surface):
    v=replace(c,targets=observations([]))
    local,flex=local_with_scale(e,v,hist['TwoSpeed'][c.day],'TwoSpeed',num,prior,ctrl,1.5)
    g=knots(v)
    raw=e.martingale_put(collapse(local),v.steps,g[1:-1],num['eval_paths'],num['seed'])
    base=e.convex_put(g,np.r_[0.,raw,2.])
    sl,y=conditioned(e,v,collapse(flex),surface,_family('TwoSpeed'),num)
    return g,base,sl.grid,y['common']

def compute(job):
    mask,model,out,bk,quiet,*dates=job
    root,start,end=dates if dates else (ROOT,START,STOP if mask is not None else None)
    ctrl=load_components();prior=frozen();num=PRECISION['high']
    surface=load_surface();cfg=read_fit()
    code=str(mask) if mask is not None else 'reserve'
    with Stratified(bk) as e,threadpool_limits(1):
        m,cs,stop=books(e,mask,root,start,end)
        pg=Progress('Strike block '+code+' | '+model,len(cs),not quiet,'books')
        name='TwoSpeed' if model=='AfterFit' else model
        hist=prepare_states(e,m,VarianceComponents(**ctrl['chosen']),num,prior,name,stop)
        rows=[]
        for j,c in enumerate(cs,1):
            if model=='AfterFit':g,a,g0,old=after_fit(e,c,hist,num,prior,ctrl,surface)
            else:g,a,g0,old=price_inputs(e,c,hist,name,num,prior,ctrl,surface)
            x,y=combine(g,smile(e,c,g,[a],cfg)[0],g0,old)
            t=c.targets
            rows.extend([c.day,c.series,c.steps,int(k),b,h,c.forward,c.discount,px,r]
                 for k,b,h,px,r in zip(t.strike,t.bid,t.ask,at(c,x,y,t.strike),at(c,g,a,t.strike)))
            pg.update(j,c.day)
    write_csv(Path(out)/(code+'_'+model+'.csv.gz'),META+['common','raw'],rows)
    return code+' '+model

def rotate(out,backend='cpu',workers=6,quiet=False):
    Path(out).mkdir(parents=True,exist_ok=True)
    jobs=[(None,'AfterFit',out,backend,quiet)]+[(m,n,out,backend,quiet) for m in range(4) for n in NAMES]
    pg=Progress('Rotation',len(jobs),not quiet,'fits')
    if workers==1:
        for i,j in enumerate(jobs,1):pg.update(i,compute(j),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            for i,r in enumerate(as_completed([pool.submit(compute,j) for j in jobs]),1):pg.update(i,r.result(),True)
