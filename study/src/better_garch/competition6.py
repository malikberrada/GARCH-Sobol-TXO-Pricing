"""Compare one-speed, two-speed and collapsed models on identical visible quotes."""
from pathlib import Path
from contextlib import ExitStack
import numpy as np
from .curves6 import knots, books
from .path6 import GRID,NAMES,SEEDS
from .engine import Engine
from .market import observations
from .progress import Progress
from .books import ROOT
from .acquire import write_csv
from .convergence import write_table
from .robust import resample,BLOCKS
from dataclasses import replace

def weights(c,g,curves):
    # Identical predictive stacking within each architecture for all model variants.
    v=c.visible
    k=v.strike/c.forward
    d=c.forward*c.discount
    if len(k)<3:return np.full(curves.shape[:2],1./curves.shape[1])
    y=d*np.array([[np.interp(k,g,w) for w in row] for row in curves])
    # Error floor accounts for a uniform fill in the observed spread plus one tick.
    floor=np.hypot(.5,(v.ask-v.bid)/np.sqrt(12))
    r=y-v.mid
    loss=(np.mean(r*r+floor**2,axis=2))
    # Smooth selection with effective count capped to limit strike dependence.
    w=(loss.min(axis=1,keepdims=True)/loss)**(min(len(k),12)/2.)
    return w/w.sum(axis=1,keepdims=True)

def state_mix(c,g,curves):
    return np.einsum('ma,mak->mk',weights(c,g,curves),curves)

def stats(meta,base,methods,blocks=BLOCKS):
    dates,idx=np.unique(meta[:,0],return_inverse=True)
    bid=meta[:,4].astype(float);ask=meta[:,5].astype(float)
    truth=.5*(bid+ask);step=meta[:,2].astype(int)
    out=[];cells=[];ia=[];ib=[];mat=[]
    for j,method in enumerate(methods):
        pred=base[:,j]
        for label,err in [('price',pred-truth[:,None]),('spread',(pred-truth[:,None])/np.hypot(1.,ask-bid)[:,None])]:
            sse=np.zeros((len(dates),3));np.add.at(sse,idx,err*err)
            for alt in (0,2):
                cells.append((method+'_'+label,NAMES[alt]))
                ia.append(len(mat)*3+1);ib.append(len(mat)*3+alt)
            mat.append(sse)
            out.append(dict(method=method,metric=label,quotes=len(pred),dates=len(dates),
                            **dict(zip(NAMES,np.sqrt(np.mean(err**2,axis=0))))))
    ci=[]
    for b in blocks:ci.extend(resample(np.column_stack(mat),b,pairs=cells,ia=ia,ib=ib))
    return out,ci

def competition(folder,out,quiet=False,seeds=SEEDS,root=ROOT,start=None,stop=None):
    folder=Path(folder);out=Path(out);out.mkdir(exist_ok=True,parents=True)
    labels=[];pred=[];weights_table=[]
    with Engine('cpu') as e,ExitStack() as stack:
        m,cs,_=books(e,None,root,start,stop)
        files=[[[stack.enter_context(np.load(folder/f'{n}_{i}_{s}.npz')) for i in range(len(GRID))] for n in NAMES] for s in seeds]
        pg=Progress('Select persistence on visible strikes',len(cs),not quiet,'books')
        methods=[str(v) for v in GRID]+['visible']
        for j,c in enumerate(cs,1):
            key=c.day+'_'+c.series;g=knots(c)
            a=np.mean([[[f[key] for f in r] for r in rows] for rows in files],axis=0)
            w=weights(replace(c,targets=observations([])),g,a)
            for n,wi in zip(NAMES,w):weights_table.append([c.day,c.series,n,*wi])
            z=np.concatenate([a,np.einsum('ma,mak->mk',w,a)[:,None,:]],axis=1)
            v=np.array([[np.interp(c.targets.strike/c.forward,g,p) for p in r] for r in z])
            pred.append(c.forward*c.discount*v.transpose(2,1,0))
            labels.extend([[c.day,c.series,c.steps,int(k),b,h] for k,b,h in zip(c.targets.strike,c.targets.bid,c.targets.ask)])
            pg.update(j,c.day)
    P=np.concatenate(pred)
    if not np.isfinite(P).all():raise FloatingPointError('Nonfinite estimates')
    write_csv(out/'matched.csv.gz',['date','series','steps','strike','bid','ask']+[name+'_'+method for method in methods for name in NAMES],
              [l+list(v.ravel()) for l,v in zip(labels,P)])
    write_csv(out/'persistence.csv.gz',['date','series','model',*map(str,GRID)],weights_table)
    scores,ci=stats(np.array(labels),P,methods)
    write_table(out/'rmse.csv',scores)
    write_table(out/'ci.csv',ci)
    return scores[-2:]
