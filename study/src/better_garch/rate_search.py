"""Additional symmetric rate search. Disjoint development masks vs dispersion selection."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits

from .books import ROOT
from .cli import save
from .accuracy import frozen
from .component_api import load_components,raw_price,collapse
from .components import VarianceComponents,component_states,parent_dynamics
from .engine import array
from .market import Market
from .progress import Progress
from .stratified import Stratified
from .temporal import states
from .tails import local_with_scale

P=parent_dynamics().physical
BASE=P.beta+P.alpha*P.gamma**2
FAST=.68
SLOW=.995
RATES=(.70,.76,.82,.88,.915,BASE,.975,.989)
DEV_SEEDS=(19477,49057)
DEV_NUM=dict(state_paths=128,fit_paths=128,eval_paths=2048)
FAMILIES=('one','two')


def rates(rho):
    return VarianceComponents(FAST,SLOW,(rho-FAST)/(SLOW-FAST))


def single(rho):
    q=(1-rho)/(1-BASE)
    return replace(parent_dynamics(),physical=replace(P,omega=P.omega*q,
                   beta=1.-q*(1.-P.beta),alpha=P.alpha*q))


def rate_path(engine,market,kind,rho,num):
    kw=dict(paths=num['state_paths'],seed=num['seed'],end='2027-07-01',quiet=True)
    if kind=='one':
        return states(engine,market,single(rho),**kw)
    return component_states(engine,market,rates(rho),**kw)


def close_price(e,c,a,num,parent,control):
    # Same dispersion chosen in development for both families and all regimes.
    name='OneSpeed' if len(a)==16 else 'TwoSpeed'
    v=replace(c,targets=type(c.targets)(*[np.empty(0)]*3))
    local,_=local_with_scale(e,v,a,name,num,parent,control,1.5)
    return raw_price(e,v,local,num,array(c.targets.strike/c.forward))


def _score(args):
    backend,kind,rho,fold,seed=args
    parent=frozen();control=load_components()
    num=dict(DEV_NUM,seed=seed)
    result=np.zeros((2,2))
    with Stratified(backend) as engine,threadpool_limits(1):
        m=Market(engine,ROOT,end='2026-01-01',fold=fold,quiet=True)
        for d,a in rate_path(engine,m,kind,rho,num):
            if d<'2025-01-01':continue
            for c in m.daily[d]:
                if c.steps==1 or not len(c.targets):continue
                error=close_price(engine,c,a,num,parent,control)-c.targets.mid
                result[int(d>='2025-07')]+=[error@error,len(error)]
    return result


def fit_rates(backend='cpu',workers=5,quiet=False):
    jobs=[(backend,k,r,f,s) for k in FAMILIES for r in RATES for f in (0,1) for s in DEV_SEEDS]
    bar=Progress('Persistence | same candidate count, same development quotes',len(jobs),not quiet,'fits')
    results={}
    if workers==1:
        for i,j in enumerate(jobs,1):
            results[j]=_score(j);bar.update(i,str(j[1:]))
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            pending={pool.submit(_score,j):j for j in jobs}
            for i,task in enumerate(as_completed(pending),1):
                results[pending[task]]=task.result()
                bar.update(i,str(pending[task][1:]),True)
    scores=[]
    for k in FAMILIES:
        for r in RATES:
            s=np.stack([results[j] for j in jobs if j[1:3]==(k,r)])
            if np.min(s[:,:,1])<=0 or not np.isfinite(s).all():raise ValueError('Incomplete selection panel')
            pooled=np.sqrt(s[:,:,0].sum()/s[:,:,1].sum())
            worst=np.max(np.sqrt(s[:,:,0]/s[:,:,1]))
            scores.append(dict(model=k,rho=r,pooled=pooled,worst=worst,loss=.75*pooled+.25*worst,
                               counts=s[:,:,1].astype(int).tolist(),sse=s[:,:,0].tolist()))
    best={k:min((s for s in scores if s['model']==k),key=lambda x:x['loss'])['rho'] for k in FAMILIES}
    return dict(chosen=best,scores=scores,fast=FAST,slow=SLOW,grid=list(RATES),train='2025',
                masks=[0,1],steps=[2,5],seeds=list(DEV_SEEDS),budget=DEV_NUM)


def _matched(job):
    from .experiment import inputs
    from .surface_api import PRECISION
    backend,name,rho,root,scope,quiet,*override=job
    parent=frozen();control=load_components()
    num=dict(PRECISION['high'],seed=override[0]) if override else PRECISION['high']
    kind='two' if name in ('tuned_two','collapsed') else 'one'
    with Stratified(backend) as engine,threadpool_limits(1):
        market,groups,_=inputs(engine,root,scope)
        history=dict(rate_path(engine,market,kind,rho,num))
        bar=Progress('Matched persistence | '+name,len(groups),not quiet,'books')
        out=[]
        for i,((asof,day,series),items) in enumerate(sorted(groups.items()),1):
            if asof!=day or len(items)!=1:raise ValueError('Unexpected book in regular sample')
            c=items[0][1]
            a=history[day]
            price=close_price(engine,c,collapse(a) if name=='collapsed' else a,num,parent,control)
            for k,b,s,p in zip(c.targets.strike,c.targets.bid,c.targets.ask,price):
                out.append((day,series,c.steps,int(k),b,s,p))
            bar.update(i,day)
    return out


def matched(out,backend='cpu',workers=4,quiet=False,root=ROOT,scope='primary',config=None):
    import json
    from .acquire import write_csv
    from .robust import resample,BLOCKS
    from .convergence import write_table
    if scope not in ('primary','prospective'):raise ValueError(scope)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    cfg=config or json.loads((ROOT/'rates_v5.json').read_bytes())
    r=cfg['chosen']
    choices={'tuned_two':r['two'],'tuned_one':r['one'],'matched_one':r['two'],
             'collapsed':r['two'],'parent_one':BASE}
    jobs=[(backend,n,v,root,scope,quiet) for n,v in choices.items()]
    if workers==1:
        results=[_matched(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers,len(jobs)),mp_context=get_context('spawn')) as pool:
            results=list(pool.map(_matched,jobs))
    labels=[r[:-1] for r in results[0]]
    if any([r[:-1] for r in v]!=labels for v in results):raise RuntimeError('Unpaired candidates')
    prices=np.asarray([[r[-1] for r in v] for v in results]).T
    if not np.isfinite(prices).all():raise ValueError('Non-finite predictions')
    write_csv(out/'rates.csv.gz',['date','series','steps','strike','bid','ask',*choices],
              ([*key,*p] for key,p in zip(labels,prices)))
    mid=np.array([.5*(r[-2]+r[-1]) for r in labels])
    steps=np.array([r[2] for r in labels])
    days,idx=np.unique([r[0] for r in labels],return_inverse=True)
    err=(mid[:,None]-prices)**2
    sums=[];pairs=[];ia=[];ib=[];stats=[]
    for h,use in [('1-5',steps>=1),('2-5',steps>1)]:
        ss=np.zeros((len(days),len(choices)))
        np.add.at(ss,idx[use],err[use])
        stats.append(dict(horizon=h,quotes=int(sum(use)),**dict(zip(choices,np.sqrt(err[use].mean(axis=0))))))
        for j,n in enumerate(choices):
            if not j:continue
            pairs.append((h,n))
            ia.append(len(sums)*len(choices));ib.append(ia[-1]+j)
        sums.append(ss)
    intervals=[]
    for b in BLOCKS:
        intervals.extend(resample(np.column_stack(sums),b,pairs=pairs,ia=ia,ib=ib))
    write_table(out/'rate_intervals.csv',intervals)
    write_table(out/'rate_rmse.csv',stats)
    result=dict(config=r,scope=scope,days=len(days),test_family=len(pairs),
                all_pass=all(v['positive'] for v in intervals),rmse=stats)
    save(out/'rates_summary.json',result)
    return result


def symmetric(out,backend='cpu',workers=4,quiet=False,root=ROOT,scope='primary'):
    """Exploratory common-persistence challenge with all high-budget scrambles."""
    import json
    from .acquire import write_csv
    from .convergence import write_table
    from .robust import resample,BLOCKS
    from .sensitivity import SCRAMBLES
    if scope not in ('primary','prospective'):raise ValueError(scope)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    r=json.loads((ROOT/'rates_v5.json').read_bytes())['chosen']['one']
    names=('tuned_two','tuned_one','collapsed')
    jobs=[(backend,n,r,root,scope,quiet,s) for s in SCRAMBLES for n in names]
    bar=Progress('Shared effective rate, high precision',len(jobs),not quiet,'model runs')
    results={}
    if workers==1:
        for i,j in enumerate(jobs,1):
            results[j]=_matched(j);bar.update(i,str(j[1]),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            tasks={pool.submit(_matched,j):j for j in jobs}
            for i,f in enumerate(as_completed(tasks),1):
                results[tasks[f]]=f.result();bar.update(i,str(tasks[f][1]),True)
    labels=[x[:-1] for x in results[jobs[0]]]
    if any([r[:-1] for r in v]!=labels for v in results.values()):raise RuntimeError('Unpaired trials')
    prices=np.array([[r[-1] for r in results[j]] for j in jobs]).T.reshape(len(labels),len(SCRAMBLES),len(names))
    if not np.isfinite(prices).all():raise ValueError('Non-finite predictions')
    mid=np.array([.5*(r[-2]+r[-1]) for r in labels])
    days,idx=np.unique([r[0] for r in labels],return_inverse=True)
    longer=np.array([r[2]>1 for r in labels])
    outdata=[];joint=[];pairs=[];ia=[];ib=[]
    for s,p in zip([*SCRAMBLES,'average_price'],[*prices.transpose(1,0,2),prices.mean(axis=1)]):
        write_csv(out/f'common_{s}.csv.gz',['date','series','steps','strike','bid','ask',*names],
                  ([*key,*v] for key,v in zip(labels,p)))
        for h,use in [('1-5',np.ones(len(idx),bool)),('2-5',longer)]:
            err=(p[use]-mid[use,None])**2
            ss=np.zeros((len(days),3));np.add.at(ss,idx[use],err)
            outdata.append(dict(rate=r,seed=s,horizon=h,n=len(err),**dict(zip(names,np.sqrt(err.mean(axis=0))))))
            for j,n in enumerate(names[1:],1):
                pairs.append((f'{s}_{h}',n));ia.append(3*len(joint));ib.append(3*len(joint)+j)
            joint.append(ss)
    write_table(out/'common_rate.csv',outdata)
    ints=[]
    for b in BLOCKS:
        ints.extend(resample(np.column_stack(joint),b,pairs=pairs,ia=ia,ib=ib))
    write_table(out/'common_rate_ci.csv',ints)
    return outdata


def shared_price(engine,day,series,strikes,model='SharedTwo',side='put',root=ROOT):
    """Regular close, common persistence and mean of four matched prices."""
    import json
    from datetime import date,timedelta
    from .sensitivity import SCRAMBLES
    from .surface_api import PRECISION
    from .market import Observations
    if not isinstance(engine,Stratified):raise TypeError('Use Stratified(backend)')
    if model not in ('SharedTwo','SharedOne','SharedCollapsed') or side not in ('put','call'):
        raise ValueError('Invalid model or option side')
    if day<'2026-01-01':raise ValueError('Requires a 2026 or later closing book')
    stop=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    market=Market(engine,root,end=stop,quiet=True)
    c=next((v for v in market.daily[day] if v.series==series),None)
    if c is None:raise ValueError('No eligible short-dated regular book')
    k=array(np.atleast_1d(strikes))
    if k.ndim!=1 or not len(k) or not np.isfinite(k).all() or np.min(k)<=0:
        raise ValueError('Expected positive finite strikes')
    c=replace(c,targets=Observations(k,np.zeros_like(k),np.zeros_like(k)))
    r=json.loads((ROOT/'rates_v5.json').read_bytes())['chosen']['one']
    kind='one' if model=='SharedOne' else 'two'
    prices=[]
    for seed in SCRAMBLES:
        num=dict(PRECISION['high'],seed=seed)
        a=next(a for d,a in rate_path(engine,market,kind,r,num) if d==day)
        if model=='SharedCollapsed':a=collapse(a)
        prices.append(close_price(engine,c,a,num,frozen(),load_components()))
    put=np.mean(prices,axis=0)
    return put if side=='put' else np.maximum(0.,put+c.discount*(c.forward-k))
