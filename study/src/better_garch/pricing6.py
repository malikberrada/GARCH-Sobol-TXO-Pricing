"""A common, convex, blended smile on the regular TXO book."""
from dataclasses import replace
from datetime import date,timedelta
import numpy as np
from .curves6 import BASE,knots,prepare_states
from .engine import array
from .stratified import Stratified
from .learn6 import read_fit,vector
from .component_api import initial_states,load_components,_family
from .components import VarianceComponents
from .surface_api import PRECISION,conditioned,load_surface
from .tails import local_with_scale
from .accuracy import frozen
from .market import Market,observations
from .books import ROOT
from .residual6 import common_bank

ALPHA=.25
def price_inputs(e,c,hist,model,budget,prior,ctrl,surface):
    a=initial_states({n:x[c.day] for n,x in hist.items()},model,ctrl)[1]
    v=replace(c,targets=observations([]))
    local,flex=local_with_scale(e,v,a,model,budget,prior,ctrl,1.5 if model not in ('HN','HT') else 1.)
    g=knots(v)
    raw=e.martingale_put(local,c.steps,g[1:-1],budget['eval_paths'],budget['seed'])
    base=e.convex_put(g,np.r_[0.,raw,2.])
    sl,y=conditioned(e,v,flex,surface,_family(model),budget)
    return g,base,sl.grid,y['common']

def smile(e,c,g,priors,fit):
    clean=replace(c,targets=observations([]))
    v,names=common_bank(e,clean,g,priors)
    if names!=fit['methods']:raise ValueError('The smoothing basis changed')
    return (v@vector(fit,c.steps)).T/(c.forward*c.discount)

def combine(g,base,g0,old):
    # The union of breakpoints preserves convexity of both piecewise-linear curves.
    union=np.union1d(g,g0)
    v=(1.-ALPHA)*np.interp(union,g0,old)+ALPHA*np.interp(union,g,base)
    return union,v

def at(c,g,curve,strikes):
    k=array(np.atleast_1d(strikes))/c.forward
    if k.ndim!=1 or len(k)==0 or not np.isfinite(k).all() or np.min(k)<=0:
        raise ValueError('Expected a non-empty vector of positive strikes')
    return c.forward*c.discount*np.where(k>=g[-1],k-1.,np.interp(k,g,curve))

def price6(engine,day,series,strikes,model='TwoSpeed',side='put',root=ROOT,mode='common'):
    if not isinstance(engine,Stratified):raise TypeError('Use Stratified(backend)')
    if model not in BASE or side not in ('put','call') or mode not in ('common','legacy','smoother','raw'):
        raise ValueError('Unknown model, side or mode')
    if day<'2026-01-01':raise ValueError('Limited to dates with archived common smile weights')
    end=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    m=Market(engine,root,end=end,quiet=True)
    c=next((b for b in m.daily[day] if b.series==series),None)
    if c is None:raise ValueError('Regular book is missing')
    prior=frozen();ctrl=load_components();num=PRECISION['high']
    hist=prepare_states(engine,m,VarianceComponents(**ctrl['chosen']),num,prior,model,end)
    g,a,grid,old=price_inputs(engine,c,hist,model,num,prior,ctrl,load_surface())
    if mode=='raw':y=a
    elif mode=='legacy':g,y=grid,old
    else:
        y=smile(engine,c,g,[a],read_fit())[0]
        if mode=='common':g,y=combine(g,y,grid,old)
    put=at(c,g,y,strikes)
    return put if side=='put' else np.maximum(0.,put+c.discount*(c.forward-array(np.atleast_1d(strikes))))
