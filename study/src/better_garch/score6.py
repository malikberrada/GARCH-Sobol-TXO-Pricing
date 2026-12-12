"""Matched tests. Keep contemporaneously masked data separate from the permanent reserve."""
from pathlib import Path
import numpy as np
from .market import strike_group
from .folds6 import NAMES,META
from .robust import resample,BLOCKS
from .short_panel import compressed_csv
from .acquire import write_csv
from .cli import save
from .convergence import write_table

MODES=('common','raw')
FIELDS=['mask',*META]+[p+'_'+n for p in MODES for n in NAMES]

def join(folder,mask,main=None):
    permanent=mask=='reserve'
    inp=list(compressed_csv(Path(main)/'predictions.csv.gz')) if permanent and main is not None else None
    files={}
    for n in NAMES:
        if inp is not None and n!='AfterFit':continue
        files[n]=list(compressed_csv(Path(folder)/f'{mask}_{n}.csv.gz'))
    r0=inp if inp is not None else files['HN']
    if not r0 or any(len(r)!=len(r0) for r in files.values()):raise ValueError('Unbalanced masks')
    rows=[]
    for j,r in enumerate(r0):
        if any(x[j][k]!=r[k] for x in files.values() for k in META):raise ValueError('Different quotes')
        vals=[float(files[n][j][p]) if n in files else float(r[p+'_'+n]) for p in MODES for n in NAMES]
        rows.append([mask]+[r[k] for k in META]+vals)
    return rows

def score(rows,out,quiet=False):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if not rows:raise ValueError('Empty test')
    if len({(r[1],r[2],r[4]) for r in rows})!=len(rows):raise ValueError('Repeated strike')
    for r in rows:
        k=int(r[4]);a=float(r[6]);b=float(r[5])
        fold=-1 if r[0]=='reserve' else int(r[0])
        if (strike_group(k)!=fold or not .93<=k/float(r[7])<1 or not 1<=int(r[3])<=5
            or not 0<b<=a<float(r[8])*k or a-b>max(2.,.175*(a+b))):
            raise ValueError('Population or masking error')
    rows=sorted(rows,key=lambda r:(r[1],r[2],int(r[4])))
    write_csv(out/'paired.csv.gz',FIELDS,rows)
    values=np.asarray([r[9:] for r in rows],float).reshape(-1,len(MODES),len(NAMES))
    if not np.isfinite(values).all() or values.min()<0:raise ValueError('Invalid prices')
    dates,ix=np.unique([r[1] for r in rows],return_inverse=True)
    mids=np.array([.5*(float(r[5])+float(r[6])) for r in rows])
    steps=np.array([int(r[3]) for r in rows])
    masks=np.array([str(r[0]) for r in rows])
    scores=[];intervals=[];diag=[];jack=[]
    t=NAMES.index('TwoSpeed');a=NAMES.index('AfterFit')
    for j,mode in enumerate(MODES):
        diff=abs(values[:,j,t]-values[:,j,a])
        for h in range(1,6):
            ok=steps==h
            if not ok.any():continue
            diag.append(dict(mode=mode,steps=h,n=int(ok.sum()),mean_abs=float(diff[ok].mean()),max_abs=float(diff[ok].max())))
            if h==1 and diff[ok].max()>1.e-6:
                raise ValueError('One-step future transition should have no effect')
        err=(values[:,j]-mids[:,None])**2
        for m in ['all',*sorted(set(masks))]:
            use=(masks==m) if m!='all' else np.ones(len(masks),bool)
            if m!='all' and use.all():continue
            scores.append(dict(mode=mode,mask=m,quotes=int(use.sum()),dates=len(np.unique(ix[use])),
                    **dict(zip(NAMES,np.sqrt(err[use].mean(axis=0))))))
        sums=np.zeros((len(dates),len(NAMES)));np.add.at(sums,ix,err)
        pairs=[(mode,n) for n in NAMES if n!='TwoSpeed']
        ia=[t]*len(pairs);ib=[NAMES.index(n) for _,n in pairs]
        for k in ib:
            left=sums.sum(axis=0)-sums
            if len(dates)>1 and left[:,k].min()>0:
                g=100*(1-np.sqrt(left[:,t]/left[:,k]))
                jack.append(dict(mode=mode,control=NAMES[k],min_gain_pct=g.min(),max_gain_pct=g.max(),
                     drop_min=dates[g.argmin()],drop_max=dates[g.argmax()],wins=int((g>0).sum()),dates=len(g)))
        if len(dates)>=40:
            for block in BLOCKS:
                intervals+=resample(sums,block,pairs=pairs,ia=ia,ib=ib)
    write_table(out/'rmse.csv',scores);write_table(out/'transition.csv',diag)
    if intervals:write_table(out/'intervals.csv',intervals)
    if jack:write_table(out/'delete_date.csv',jack)
    decision={'dates':len(dates),'quotes':len(rows),'first':str(dates[0]),'last':str(dates[-1]),
              'family_size':len(NAMES)-1,'blocks':list(BLOCKS),'sufficient_dates':bool(intervals)}
    for group,names in [('references',('HN','HT')),('speeds',('OneSpeed','Collapsed','AfterFit'))]:
        decision[group]=bool(intervals) and all(r['positive'] for r in intervals if r['mode']=='common' and r['control'] in names)
    save(out/'decision.json',decision)
    return decision

def evaluate(folder,main,out,quiet=False):
    out=Path(out)
    a=score(join(folder,'reserve',main),out/'reserve',quiet)
    other=[r for m in range(4) for r in join(folder,m)]
    if any(not '2026-01-01'<=r[1]<'2026-12-01' for r in other):raise ValueError('Rotation cutoff')
    b=score(other,out/'rotation',quiet)
    return a,b
