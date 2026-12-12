"""Sensitivity to four earlier years, with no chronological independence claim."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from contextlib import ExitStack
from multiprocessing import get_context
from pathlib import Path
import numpy as np
from .curves6 import books,knots
from .path6 import BASE,NAMES,GRID,task
from .competition6 import stats
from .books import ROOT
from .engine import Engine
from .acquire import write_csv
from .convergence import write_table
from .progress import Progress

YEARS=range(2022,2026)
def historybank(folder,backend='cpu',workers=6,quiet=False):
    jobs=[]
    for year in YEARS:
        out=Path(folder)/str(year)
        out.mkdir(parents=True,exist_ok=True)
        for name in NAMES:
            jobs.append((BASE,name,7841,out,backend,quiet,ROOT,f'{year}-01-01',f'{year+1}-01-01','high'))
    pg=Progress('Historical checks',len(jobs),not quiet,'models')
    if workers==1:
        for i,job in enumerate(jobs,1):pg.update(i,task(job),True)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
            for i,j in enumerate(as_completed([pool.submit(task,v) for v in jobs]),1):
                pg.update(i,j.result(),True)

def historical(folder,out,quiet=False):
    folder=Path(folder);out=Path(out);out.mkdir(exist_ok=True,parents=True)
    labels=[];prices=[];scores=[];intervals=[]
    pg=Progress('Inventory and date-block intervals',len(YEARS)+1,not quiet,'samples')
    with Engine('cpu') as e:
        for i,year in enumerate(YEARS,1):
            _,cs,_=books(e,None,ROOT,f'{year}-01-01',f'{year+1}-01-01')
            meta=[];p=[]
            with ExitStack() as stack:
                files=[stack.enter_context(np.load(folder/str(year)/f'{n}_{GRID.index(BASE)}_7841.npz')) for n in NAMES]
                for c in cs:
                    key=c.day+'_'+c.series;g=knots(c)
                    t=c.targets
                    p.extend(c.forward*c.discount*np.column_stack([np.interp(t.strike/c.forward,g,f[key]) for f in files]))
                    meta.extend([[c.day,c.series,c.steps,int(k),b,h] for k,b,h in zip(t.strike,t.bid,t.ask)])
            if not np.isfinite(p).all():raise FloatingPointError('Nonfinite estimates')
            a,b=stats(np.array(meta),np.asarray(p)[:,None,:],[str(year)])
            scores+=a;intervals+=b;labels+=meta;prices+=p
            pg.update(i,str(year))
    a,b=stats(np.array(labels),np.asarray(prices)[:,None,:],['2022-25'])
    scores+=a;intervals+=b
    write_csv(out/'history.csv.gz',['date','series','steps','strike','bid','ask',*NAMES],
              [lab+list(px) for lab,px in zip(labels,prices)])
    write_table(out/'rmse.csv',scores);write_table(out/'ci.csv',intervals)
    pg.update(len(YEARS)+1,'test')
    return a
