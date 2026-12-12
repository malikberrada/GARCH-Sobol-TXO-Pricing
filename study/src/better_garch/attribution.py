"""Matched retrospective changes and conditional sample-size diagnostics."""
import csv
from pathlib import Path
import numpy as np
from scipy.special import ndtri

from .component_api import MODES
from .convergence import write_table
from .robust import resample,BLOCKS
from .short_panel import compressed_csv


def attribution(high,old,quiet=False):
    high,old=Path(high),Path(old)
    def key(r):
        return (r['date'],r['asof'],r['series'],r['strike'])
    known=['regular_replay','december_replay']
    v4={key(r):r for label in known for r in compressed_csv(old/(label+'.csv.gz'))}
    v5={key(r):r for r in compressed_csv(high/'predictions.csv.gz') if r['panel'] in known}
    if v5.keys()!=v4.keys() or len(v5)!=3377:raise ValueError('Different populations')
    models=['v04','strata','tail']
    e=[];days=[]
    for k,b in sorted(v5.items()):
        a=v4[k]
        if any(a[j]!=b[j] for j in ('bid','ask','forward','steps','discount','expiry')):
            raise ValueError('Different market records')
        y=.5*(float(b['bid'])+float(b['ask']))
        days.append(k[0])
        e.append([float(row[n+'_'+m])-y for row,n in ((a,'TwoSpeed'),(b,'FixedTwo'),(b,'TwoSpeed')) for m in MODES])
    dates,idx=np.unique(days,return_inverse=True)
    ss=np.zeros((len(dates),12))
    np.add.at(ss,idx,np.square(e))
    ia=[];ib=[];pairs=[]
    for i,j in [(2,0),(1,0),(2,1)]:
        for k,m in enumerate(MODES):
            ia.append(i*4+k);ib.append(j*4+k)
            pairs.append((m,models[i]+'_vs_'+models[j]))
    out=[]
    for block in BLOCKS:
        out.extend(resample(ss,block,pairs=pairs,ia=ia,ib=ib))
    write_table(high/'attribution.csv',out)
    return out


def planning(high):
    """Normal approximation, holding historical block standard errors and cutoffs fixed."""
    high=Path(high)
    with (high/'intervals.csv').open(encoding='utf-8') as f:
        rows=[r for r in csv.DictReader(f) if r['panel']=='primary' and r['mode']=='local']
    estimates=[]
    for r in rows:
        n=int(r['dates']);se=float(r['se_log']);crit=float(r['critical'])
        scale=(crit+ndtri(.80))*se*np.sqrt(n)
        for size in (100,120,207,500,1000):
            estimates.append(dict(block=r['block'],control=r['control'],dates=size,
                    approx_detectable_gain_pct=-100*np.expm1(-scale/np.sqrt(size)),
                    approx_dates_for_1pct=int(np.ceil((scale/np.log(.99))**2)),
                    approx_dates_for_2pct=int(np.ceil((scale/np.log(.98))**2))))
    write_table(high/'planning.csv',estimates)
    return estimates
