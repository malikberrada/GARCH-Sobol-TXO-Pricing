"""Retrospective test of transfer across disjoint TXO panels.

Resample the union of dates once per replication, even if some panels are
empty on a given date. Include four rivals and the pooled comparison.
"""
from pathlib import Path
import numpy as np

from .cli import save
from .convergence import write_table
from .progress import Progress
from .robust import resample, BLOCKS, CONTROLS
from .short_panel import compressed_csv


def transport(folder,quiet=False):
    folder=Path(folder)
    rows=list(compressed_csv(folder/'predictions.csv.gz'))
    days,idx=np.unique([r['date'] for r in rows],return_inverse=True)
    names=('TwoSpeed',*CONTROLS)
    panel=np.array([r['panel'] for r in rows])
    terms=np.array([int(r['steps']) for r in rows])
    regular=np.isin(panel,['regular_replay','december_replay'])
    groups={'regular_1':regular&(terms==1),'regular_2_5':regular&(terms>1),
            'deep':panel=='deep_regular','night':np.char.startswith(panel,'night'),
            'longer':panel=='regular_6_10','calls':panel=='calls'}
    if not np.all(np.sum(list(groups.values()),axis=0)==1):raise ValueError('Expected a partition')
    groups['pooled']=np.ones(len(rows),bool)
    sq=np.array([[(float(r[n+'_local'])-(float(r['bid'])+float(r['ask']))/2)**2
                  for n in names] for r in rows])
    ia=[];ib=[];pairs=[];stats=[];sums=[]
    for label,use in groups.items():
        ss=np.zeros((len(days),len(names)))
        np.add.at(ss,idx[use],sq[use])
        for j,n in enumerate(CONTROLS,1):
            pairs.append((label,n))
            ia.append(len(sums)*len(names));ib.append(ia[-1]+j)
        sums.append(ss)
        stats.append(dict(group=label,quotes=int(sum(use)),dates=len(np.unique(idx[use])),
                          **dict(zip(names,np.sqrt(np.mean(sq[use],axis=0))))))
    out=[]
    bar=Progress('Shared dates across panels',len(BLOCKS),not quiet,'blocks')
    for i,b in enumerate(BLOCKS,1):
        out.extend(resample(np.column_stack(sums),b,pairs=pairs,ia=ia,ib=ib))
        bar.update(i,str(b))
    write_table(folder/'transport_rmse.csv',stats)
    write_table(folder/'transport_ci.csv',out)
    summary=dict(n=len(rows),union_dates=len(days),family=len(pairs),blocks=list(BLOCKS),
            simultaneous_positive={label:[n for n in CONTROLS if all(
            r['positive'] for r in out if r['mode']==label and r['control']==n)]
            for label in groups})
    save(folder/'transport.json',summary)
    return summary
