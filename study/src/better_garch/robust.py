"""Paired inference, familywise simultaneous confidence sets and stability diagnostics."""
from pathlib import Path
import hashlib
import json

import numpy as np
from threadpoolctl import threadpool_limits

from .acquire import reserved
from .cli import save
from .convergence import write_table
from .experiment import LABELS, MODELS, MODES
from .progress import Progress
from .short_panel import compressed_csv

BLOCKS=(5,2,10,20)
BOOT=10000
RNG=501209
CONTROLS=('HN','HT','OneSpeed','Collapsed')
PAIRS=[(m,b) for m in MODES for b in CONTROLS]
NAMES=[n+'_'+m for n in MODELS for m in MODES]
I=np.array([NAMES.index('TwoSpeed_'+m) for m,b in PAIRS])
J=np.array([NAMES.index(b+'_'+m) for m,b in PAIRS])


def gain(x):
    return -100*np.expm1(-x)


def logratio(ss,ia=I,ib=J):
    if np.any(ss<=0):raise ValueError('Need strictly positive aggregate squared loss')
    return .5*(np.log(ss[...,ib])-np.log(ss[...,ia]))


def resample(ss,block,repeats=BOOT,*,pairs=PAIRS,ia=I,ib=J):
    n=len(ss)
    if block>n//2:raise ValueError('Insufficient dates for this block length')
    rng=np.random.default_rng(RNG+block)
    # Circular sums computed once per offset, preserving all strikes and
    # maturities together. Trim only the last sampled block to n dates.
    def windows(w):
        return sum(np.roll(ss,-i,axis=0) for i in range(w))
    whole,tail=divmod(n,block)
    regular=windows(block)
    short=windows(tail) if tail else None
    draws=[]
    for start in range(0,repeats,128):
        ix=rng.integers(0,n,(min(128,repeats-start),whole+bool(tail)))
        s=regular[ix[:,:whole]].sum(axis=1)
        if tail:s+=short[ix[:,-1]]
        draws.append(logratio(s,ia,ib))
    z=np.concatenate(draws)
    point=logratio(ss.sum(axis=0),ia,ib)
    se=z.std(axis=0,ddof=1)
    keep=se>1.e-12
    pivot=np.zeros_like(z)
    pivot[:,keep]=np.abs((z[:,keep]-point[keep])/se[keep])
    peaks=pivot.max(axis=1)
    crit=np.quantile(peaks,.95,method='higher')
    marginal=np.quantile(z,[.025,.975],axis=0)
    result=[]
    for j,(mode,ctrl) in enumerate(pairs):
        lo,hi=gain(point[j]+np.array([-1.,1.])*crit*se[j])
        adj=(1+np.sum(peaks>=abs(point[j]/se[j])))/(1+repeats) if keep[j] else 1.
        result.append(dict(mode=mode,control=ctrl,block=block,dates=n,gain_pct=gain(point[j]),
                    lo_pointwise=gain(marginal[0,j]),hi_pointwise=gain(marginal[1,j]),
                    lo_sim=lo if keep[j] else min(0.,lo),hi_sim=hi if keep[j] else max(0.,hi),
                    p_adjusted=adj,se_log=se[j],critical=crit,repeats=repeats,
                    positive=bool(keep[j] and lo>0.)))
    return result


def validate(rows):
    seen=set()
    for r in rows:
        k=int(r['strike']);d=r['date'];p=r['panel'];f=float(r['forward'])
        key=d,r['series'],r['asof'],k,r['side']
        if key in seen or not reserved(k):raise ValueError('Duplicate or unmasked strike')
        seen.add(key)
        bid,ask=float(r['bid']),float(r['ask'])
        ratio=k/f;h=int(r['steps'])
        if (p.startswith('night') and r['asof']>=d) or (not p.startswith('night') and r['asof']!=d):
            raise ValueError('Information cutoff violation')
        ok=1.<ratio<=1.07 if p=='calls' else (.88<=ratio<.93 if p=='deep_regular' else .93<=ratio<1.)
        if not (ok and 0<bid<=ask and ask-bid<=max(2.,.35*(bid+ask)*.5)):
            raise ValueError('Quote mask violation')
        if (p=='calls')!=(r['side']=='C') or not ((6<=h<=10) if p=='regular_6_10' else (1<=h<=5)):
            raise ValueError('Invalid option label')
        if (p=='prospective') != ('2027-01-01'<=d<='2027-06-30'):
            raise ValueError('Prospective panel mismatch')


def report(folder,quiet=False):
    folder=Path(folder)
    file=folder/'predictions.csv.gz'
    run=json.loads((folder/'run.json').read_bytes())
    if hashlib.sha256(file.read_bytes()).hexdigest()!=run['sha256']:
        raise ValueError('Prices do not match the run metadata')
    rows=list(compressed_csv(file))
    if not rows or len(rows)!=run['n']:raise ValueError('Incomplete sample')
    validate(rows)
    dates=np.array([r['date'] for r in rows])
    labels=np.array([r['panel'] for r in rows])
    steps=np.array([int(r['steps']) for r in rows])
    bid,ask=np.array([[float(r[k]) for r in rows] for k in ('bid','ask')])
    values=np.array([[float(r[k]) for k in NAMES] for r in rows])
    if not np.isfinite(values).all() or (values<0.).any():raise ValueError('Invalid model prices')
    err=values-.5*(bid+ask)[:,None]
    inside=(values>=bid[:,None])&(values<=ask[:,None])
    prospective=run['scope']=='prospective'
    if prospective and not np.all(labels=='prospective'):raise ValueError('Unexpected holdout data')
    primary=(labels=='prospective') if prospective else np.isin(labels,['regular_replay','december_replay'])
    if not prospective and primary.sum()!=3377:raise ValueError('Unexpected retrospective population')
    groups={'primary':primary,'one_day':primary&(steps==1),'two_to_five':primary&(steps>1)}
    if not prospective:
        groups.update({str(p):labels==p for p in np.unique(labels)})
        groups['additional_short']=np.isin(labels,['deep_regular','night_gap','night_december'])
        groups['all_puts']=labels!='calls'
    groups.update({'Q'+str(q):primary & np.array([(int(d[5:7])-1)//3+1==q for d in dates]) for q in range(1,5)})
    intervals=[];metrics=[];influence=[]
    bar=Progress('Paired circular blocks and deletion tests',len(groups),not quiet,'panels')
    for index,(label,use) in enumerate(groups.items(),1):
        bar.update(index-1,label)
        if not use.any():continue
        date,inv=np.unique(dates[use],return_inverse=True)
        n=len(date);e=err[use];covered=inside[use]
        ss=np.zeros((n,len(NAMES)))
        np.add.at(ss,inv,e*e)
        total=ss.sum(axis=0)
        counts=np.bincount(inv)
        for j,col in enumerate(NAMES):
            model,mode=col.split('_')
            metrics.append(dict(panel=label,quotes=len(e),dates=n,model=model,mode=mode,
                  rmse=(total[j]/len(e))**.5,mae=np.mean(abs(e[:,j])),
                  bias=e[:,j].mean(),inside_pct=100*covered[:,j].mean(),
                  equal_date_rmse=np.mean(ss[:,j]/counts)**.5))
        if n<15:continue
        lengths=BLOCKS if label=='primary' else (5,)
        for block in lengths:
            if 2*block<=n:
                intervals.extend(dict(panel=label,quotes=len(e),**s) for s in resample(ss,block))
        if label=='primary':
            for grouping,key in [('day',date),('month',np.array([d[:7] for d in date]))]:
                keys,ix=np.unique(key,return_inverse=True)
                if len(keys)<2:continue
                sub=np.zeros((len(keys),len(NAMES)))
                np.add.at(sub,ix,ss)
                changes=gain(logratio(total-sub))
                for j,(mode,ctrl) in enumerate(PAIRS):
                    influence.append(dict(delete=grouping,mode=mode,control=ctrl,worst_gain_pct=min(changes[:,j]),
                                    omitted=keys[np.argmin(changes[:,j])],best_gain_pct=max(changes[:,j]),
                                    unit_wins=int(np.sum(sub[:,I[j]]<sub[:,J[j]])),units=len(keys)))
    bar.update(len(groups),'done',True)
    tests=[r for r in intervals if r['panel']=='primary']
    if len(tests)!=len(BLOCKS)*len(PAIRS):raise ValueError('Not enough primary dates for the full robustness analysis')
    def passes(required):
        return all(r['positive'] for r in tests if (r['mode'],r['control']) in required)
    verdict=dict(sample='2027 H1' if prospective else 'retrospective 2026',
       primary_quotes=int(primary.sum()),primary_dates=len(np.unique(dates[primary])),
       min_date=str(min(dates[primary])),max_date=str(max(dates[primary])),
       method='circular dates, centered max absolute standardized log RMSE ratios, two-sided 95%',
       family=len(PAIRS),blocks=list(BLOCKS),replicates=BOOT,
       two_speed_local=passes([('local',b) for b in ['OneSpeed','Collapsed']]),
       both_benchmarks_all_four=passes([(m,b) for m in MODES for b in ('HN','HT')]),
       both_benchmarks_local=passes([('local',b) for b in ('HN','HT')]),
       both_benchmarks_prior=passes([('prior',b) for b in ('HN','HT')]))
    write_table(folder/'metrics.csv',metrics)
    write_table(folder/'intervals.csv',intervals)
    if influence:write_table(folder/'deletions.csv',influence)
    save(folder/'decision.json',verdict)
    return verdict
