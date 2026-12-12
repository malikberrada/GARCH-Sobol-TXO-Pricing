"""Rebuild both common smiles and log the whole paired panel."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter
from threadpoolctl import threadpool_limits
import json
import numpy as np
from .market import observations
from .curves6 import books,BASE
from .pricing6 import price_inputs,smile,at,combine
from .components import VarianceComponents
from .accuracy import frozen
from .component_api import load_components
from .surface_api import PRECISION, load_surface
from .stratified import Stratified
from .experiment import prepare_states
from .progress import Progress
from .books import ROOT
from .cli import save
from .learn6 import read_fit
from .acquire import write_csv,reserved
from .forward_test import digest
from .convergence import write_table
from .short_panel import compressed_csv
from .robust import resample,BLOCKS

META=['date','series','steps','strike','bid','ask','forward','discount']
POLICIES=['legacy','smoother','common','raw']
FIELDS=META+[p+'_'+m for p in POLICIES for m in BASE]
def single(args):
    name,bk,quiet,root,start,stop=args
    ctrl=load_components();spec=VarianceComponents(**ctrl['chosen']);prior=frozen()
    num=PRECISION['high'];surface=load_surface();cfg=read_fit()
    with Stratified(bk) as e,threadpool_limits(1):
        m,cs,stop=books(e,None,root,start,stop)
        p=Progress('Common smile | '+name,len(cs),not quiet,'books')
        history=prepare_states(e,m,spec,num,prior,name,stop)
        labels=[];values=[]
        for j,c in enumerate(cs,1):
            g,base,g0,old=price_inputs(e,c,history,name,num,prior,ctrl,surface)
            h=smile(e,c,g,[base],cfg)[0]
            x,y=combine(g,h,g0,old)
            k=c.targets.strike
            vals=np.column_stack([at(c,g0,old,k),at(c,g,h,k),at(c,x,y,k),at(c,g,base,k)])
            np.testing.assert_allclose(vals[:,2],.75*vals[:,0]+.25*vals[:,1],atol=1.e-9)
            values.append(vals)
            labels.extend([c.day,c.series,c.steps,int(v),b,a,c.forward,c.discount]
                for v,b,a in zip(k,c.targets.bid,c.targets.ask))
            p.update(j,c.day)
        return labels,np.concatenate(values),e.name

def trial(out,backend='cpu',workers=5,quiet=False,pilot=False):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    t=perf_counter()
    root=ROOT;start=stop=None
    if pilot:
        from .pilot6 import extend
        root=extend(out/'projected');start='2026-12-11';stop='2026-12-12'
    jobs=[(m,backend,quiet,root,start,stop) for m in BASE]
    if workers==1:r=[single(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers,len(jobs)),mp_context=get_context('spawn')) as pool:
            r=list(pool.map(single,jobs))
    if not all(v[0]==r[0][0] for v in r):raise ValueError('Unpaired estimates')
    y=np.stack([v[1] for v in r],axis=2)
    labels=r[0][0]
    file=out/'predictions.csv.gz'
    write_csv(file,FIELDS,[lab+list(v.ravel()) for lab,v in zip(labels,y)])
    save(out/'run.json',dict(version='0.6.0',pilot=pilot,n=len(labels),sha256=digest(file),
           engine=r[0][2],elapsed=perf_counter()-t,workers=workers,precision=PRECISION['high'],
           fit_sha256=digest(ROOT/'fit6.json')))
    return audit(out,quiet)

def audit(out,quiet=False):
    out=Path(out);file=out/'predictions.csv.gz'
    manifest=json.loads((out/'run.json').read_bytes())
    rows=list(compressed_csv(file))
    if digest(file)!=manifest['sha256'] or len(rows)!=manifest['n']:raise ValueError('Checksum error')
    if manifest['fit_sha256']!=digest(ROOT/'fit6.json') or manifest['precision']!=PRECISION['high']:
        raise ValueError('Unregistered weights or path budget')
    pilot=manifest['pilot']
    if not rows or list(rows[0])!=FIELDS:raise ValueError('Invalid columns')
    if len({(r['date'],r['series'],r['strike']) for r in rows})!=len(rows):raise ValueError('Duplicate')
    for r in rows:
        k=int(r['strike']);b=float(r['bid']);a=float(r['ask'])
        if (not reserved(k) or not .93<=k/float(r['forward'])<1. or not 1<=int(r['steps'])<=5 or
            not 0.<b<=a<float(r['discount'])*k or a-b>max(2.,.175*(a+b)) or
            (not '2026-01-02'<=r['date']<='2026-12-10' if not pilot else r['date']!='2026-12-11')):
            raise ValueError('Wrong population')
    d,idx=np.unique([r['date'] for r in rows],return_inverse=True)
    if (len(rows),len(d))!=((9,1) if pilot else (3377,207)):raise ValueError('Wrong coverage')
    y=np.array([[float(r[n]) for n in FIELDS[len(META):]] for r in rows]).reshape(len(rows),len(POLICIES),len(BASE))
    if not np.isfinite(y).all() or np.min(y)<0.:raise ValueError('Invalid prices')
    np.testing.assert_allclose(y[:,2],.75*y[:,0]+.25*y[:,1],rtol=1.e-11,atol=1.e-9)
    bid,ask=np.array([[float(r[n]) for r in rows] for n in ('bid','ask')])
    mid=.5*(bid+ask)
    spreads=np.hypot(1.,ask-bid)
    scores=[];pair_names=[];losses=[];ia=[];ib=[];months=[]
    main=BASE.index('TwoSpeed')
    for j,mode in enumerate(POLICIES):
        er=y[:,j]-mid[:,None]
        e=er**2
        for k,n in enumerate(BASE):
            by_day=np.bincount(idx,e[:,k])
            scores.append(dict(mode=mode,model=n,quotes=len(y),dates=len(d),rmse=float(np.sqrt(e[:,k].mean())),
                 mae=float(abs(er[:,k]).mean()),bias=float(er[:,k].mean()),
                 inside_pct=float(100*np.mean((y[:,j,k]>=bid)&(y[:,j,k]<=ask))),
                 spread_rmse=float(np.sqrt(np.mean(e[:,k]/spreads**2))),
                 equal_date_rmse=float(np.sqrt(np.mean(by_day/np.bincount(idx))))))
        if pilot:continue
        for label,cost in [('price',e),('spread',e/spreads[:,None]**2)]:
            ss=np.zeros((len(d),len(BASE)))
            np.add.at(ss,idx,cost)
            for k,n in enumerate(BASE):
                if k!=main:
                    offset=len(losses)*len(BASE)
                    ia.append(offset+main);ib.append(offset+k);pair_names.append((mode+'_'+label,n))
            losses.append(ss)
        for u in sorted(set(x[:7] for x in d)):
            pick=np.char.startswith(d,u)[idx]
            months.append(dict(mode=mode,month=u,n=int(sum(pick)),**dict(zip(BASE,np.sqrt(e[pick].mean(axis=0))))))
    write_table(out/'metrics.csv',scores)
    if not pilot:
        write_table(out/'months.csv',months)
        for k,n in enumerate(BASE):
            ia.append(2*2*len(BASE)+k);ib.append(k);pair_names.append(('new_vs_legacy',n))
        mat=np.column_stack(losses)
        pg=Progress('Paired date-block inference',len(BLOCKS),not quiet,'blocks')
        ci=[];focus=[]
        for u,b in enumerate(BLOCKS,1):
            ci.extend(resample(mat,b,pairs=pair_names,ia=ia,ib=ib))
            use=[i for i,(m,n) in enumerate(pair_names) if m=='common_price']
            focus.extend(resample(mat,b,pairs=[pair_names[t] for t in use],ia=[ia[t] for t in use],ib=[ib[t] for t in use]))
            pg.update(u,str(b))
        write_table(out/'simultaneous.csv',ci)
        write_table(out/'common_ci.csv',focus)
    return [v for v in scores if v['mode']=='common']
