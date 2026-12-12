"""Frozen same-strike experiment and pricing API. Calibration never sees targets."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter
import hashlib
import json

import numpy as np
from threadpoolctl import threadpool_limits

from .accuracy import frozen
from .acquire import reserved, write_csv
from .books import ROOT
from .cli import save
from .component_api import (MODES, _family, initial_states, load_components, parameters_at,
                            raw_price, state_stream)
from .components import VarianceComponents
from .engine import array
from .market import Market, observations
from .progress import Progress
from .short_panel import compressed_csv, panels
from .stratified import Stratified
from .surface_api import PRECISION, conditioned, load_surface
from .tails import local_with_scale, regime

MODELS=('HN','HT','OneSpeed','TwoSpeed','Collapsed','FixedOne','FixedTwo')
LABELS=('panel','date','series','expiry','asof','side','steps','strike','forward','discount','bid','ask')
STOP='2026-12-11'


def parameters(path=None):
    cfg=json.loads((Path(path) if path else ROOT/'frozen_v5.json').read_bytes())
    if cfg['version']!='0.5.0' or cfg['train_through']!='2025-12-31':
        raise ValueError('Wrong model version or training cutoff')
    return cfg


def load_calls(market,root):
    # Complementary cross-section. Call midpoints are never used as put targets.
    books={(d,c.series):c for d in market.days if '2026'<=d<STOP for c in market.daily[d]}
    obs=defaultdict(list)
    for filename in ('books.csv.gz','december_books.csv.gz'):
        for r in compressed_csv(Path(root)/filename):
            key=r['date'],r['series']
            if key not in books or not r['call_bid']:continue
            c=books[key];k=int(r['strike'])
            if not reserved(k) or not 1.<k/c.forward<=1.07:continue
            b,a=float(r['call_bid']),float(r['call_ask'])
            if 0<b<=a<c.discount*c.forward and a-b<=max(2.,.35*(a+b)/2):
                obs[key].append((k,b,a))
    return [(d,replace(books[d,s],targets=observations(v))) for (d,s),v in sorted(obs.items())]


def inputs(engine,root,scope):
    future=scope=='prospective'
    stop='2027-07-01' if future else STOP
    market=Market(engine,root,end=stop,quiet=True)
    if future:
        samples={'prospective':[(d,c) for d in market.days if '2027-01-01'<=d<stop
                                for c in market.daily[d] if len(c.targets)]}
    elif scope=='pilot':
        from .pilot import night
        samples={'night_pilot':list(night(engine,market,root))}
    elif scope=='all':
        samples=panels(engine,market,root)
        samples['calls']=load_calls(market,root)
    elif scope=='primary':
        samples=panels(engine,market,root,('regular_replay','december_replay'))
    else:
        raise ValueError(scope)
    groups=defaultdict(list)
    for label,entries in samples.items():
        for asof,c in entries:
            groups[asof,c.day,c.series].append((label,c))
    if not groups:raise ValueError('No eligible market observations')
    return market,groups,stop


def prepare_states(engine,market,spec,num,parent,name,stop):
    name={'FixedOne':'OneSpeed','FixedTwo':'TwoSpeed'}.get(name,name)
    needed=('OneSpeed','TwoSpeed') if name in ('TwoSpeed','Collapsed') else (name,)
    return {n:dict(state_stream(engine,market,n,spec,num,parent,end=stop,quiet=True))
            for n in needed}


def predict(engine,c,free,name,num,parent,surface,config,fit,strikes,local_only=False):
    base={'FixedOne':'OneSpeed','FixedTwo':'TwoSpeed'}.get(name,name)
    prior,a=initial_states(free,base,config)
    scale=1.
    if name in ('TwoSpeed','OneSpeed','Collapsed'):
        kind='OneSpeed' if name=='OneSpeed' else 'TwoSpeed'
        tag='1' if c.steps==1 else '2-5'
        scale=fit['fitted'][kind][tag]['scales'][regime(free[kind])]
    # Clear the evaluation labels even for code paths which never read them.
    visible=replace(c,targets=observations([]))
    local,flex=local_with_scale(engine,visible,a,base,num,parent,config,scale)
    k=array(strikes/c.forward)
    value=raw_price(engine,visible,local,num,k)
    if local_only:return value[:,None]
    sl,curves=conditioned(engine,visible,flex,surface,_family(base),num)
    return np.column_stack((raw_price(engine,visible,prior,num,k), value,
        sl.points(curves['common'],strikes),sl.points(curves[_family(base)],strikes)))


def market_worker(name,backend,root,scope,num,fit,local_only,quiet):
    t=perf_counter()
    with threadpool_limits(1), Stratified(backend) as engine:
        market,groups,stop=inputs(engine,root,scope)
        control=load_components()
        spec=VarianceComponents(**control['chosen'])
        parent=frozen()
        surface=None if local_only else load_surface()
        hist=prepare_states(engine,market,spec,num,parent,name,stop)
        bar=Progress(f"{name} | {num['seed']} | {num['eval_paths']}",len(groups),not quiet,'books')
        labels=[];values=[]
        for i,((asof,day,series),group) in enumerate(sorted(groups.items()),1):
            free={n:parameters_at(engine,market,hist[n],day,asof,n,num,parent) for n in hist}
            k=np.concatenate([c.targets.strike for _,c in group])
            pred=predict(engine,group[0][1],free,name,num,parent,surface,control,fit,k,local_only)
            pos=0
            for label,c in group:
                end=pos+len(c.targets)
                call=label=='calls'
                if call:
                    pred[pos:end]=np.maximum(0.,pred[pos:end]+c.discount*(c.forward-k[pos:end,None]))
                for j,x in enumerate(c.targets.strike):
                    labels.append((label,day,series,c.expiry,asof,'C' if call else 'P',c.steps,
                                  int(x),c.forward,c.discount,c.targets.bid[j],c.targets.ask[j]))
                pos=end
            values.append(pred)
            bar.update(i,day)
        mat=np.concatenate(values)
        if not np.isfinite(mat).all():raise ValueError('Non-finite prediction')
        return labels,mat,engine.name,perf_counter()-t


def study(out,backend='cpu',workers=4,scope='all',num=None,fit=None,root=ROOT,
          quiet=False,models=MODELS,local_only=False):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    fit=fit or parameters()
    num=num or PRECISION['high']
    start=perf_counter()
    bar=Progress('Evaluate paired models',len(models),not quiet,'models')
    arg=(backend,root,scope,num,fit,local_only,quiet)
    results={}
    if workers<=1:
        for i,name in enumerate(models,1):
            results[name]=market_worker(name,*arg)
            bar.update(i,name,True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            jobs={pool.submit(market_worker,n,*arg):n for n in models}
            for i,job in enumerate(as_completed(jobs),1):
                results[jobs[job]]=job.result()
                bar.update(i,jobs[job],True)
    labels=results[models[0]][0]
    if any(r[0]!=labels for r in results.values()):raise RuntimeError('Unpaired evaluation')
    if len({(x[1],x[2],x[4],x[5],x[7]) for x in labels})!=len(labels):
        raise ValueError('Repeated quote')
    if not all(reserved(x[7]) for x in labels):raise ValueError('Non-reserved strike')
    fields=[n+'_'+m for n in models for m in (('local',) if local_only else MODES)]
    prices=np.column_stack([results[n][1] for n in models])
    fn=out/'predictions.csv.gz'
    write_csv(fn,[*LABELS,*fields],([*lab,*vals] for lab,vals in zip(labels,prices)))
    report=dict(version='0.5.0',backend=results[models[0]][2],num=num,scope=scope,
        workers=workers,elapsed_seconds=perf_counter()-start,worker_seconds={n:results[n][3] for n in models},
        n=len(labels),sha256=hashlib.sha256(fn.read_bytes()).hexdigest(),
        fit_sha256=hashlib.sha256(json.dumps(fit,sort_keys=True).encode()).hexdigest())
    save(out/'run.json',report)
    return report


def price5(engine,day,series,strikes,mode='local',model='TwoSpeed',side='put',root=ROOT,
           num=None,fit=None):
    from datetime import date,timedelta
    if not isinstance(engine,Stratified):raise TypeError('Use Stratified(backend)')
    if model not in MODELS or mode not in MODES or side not in ('put','call'):
        raise ValueError('Invalid model, pricing mode or option type')
    if day<'2026-01-01':raise ValueError('Requires a 2026 or later closing book')
    stop=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    market=Market(engine,root,end=stop,quiet=True)
    c=next((v for v in market.daily[day] if v.series==series),None)
    if c is None:raise ValueError('No eligible short-dated regular book')
    strikes=array(np.atleast_1d(strikes))
    if strikes.ndim!=1 or not len(strikes) or not np.isfinite(strikes).all() or np.min(strikes)<=0:
        raise ValueError('Expected positive finite strikes')
    parent=frozen();control=load_components()
    spec=VarianceComponents(**control['chosen'])
    num=num or PRECISION['high']
    hist=prepare_states(engine,market,spec,num,parent,model,stop)
    free={n:h[day] for n,h in hist.items()}
    if mode=='prior':
        base={'FixedOne':'OneSpeed','FixedTwo':'TwoSpeed'}.get(model,model)
        prior,_=initial_states(free,base,control)
        put=raw_price(engine,c,prior,num,array(strikes/c.forward))
    else:
        values=predict(engine,c,free,model,num,parent,load_surface(),control,fit or parameters(),strikes,mode=='local')
        put=values[:,0 if mode=='local' else MODES.index(mode)]
    return put if side=='put' else np.maximum(0.,put+c.discount*(c.forward-strikes))
