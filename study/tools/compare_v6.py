"""Audit the common correction and all budget-matched replications against the release."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[1]
ref=root/'results_v6'
def read(p):
    with (gzip.open if p.suffix=='.gz' else open)(p,'rt',encoding='utf-8',newline='') as s:
        return list(csv.DictReader(s))

def compare(folder,full=False,atol=1e-6):
    for path in ['main/predictions.csv.gz','pilot/predictions.csv.gz']+(
            ['ablation/reserve/paired.csv.gz','ablation/rotation/paired.csv.gz','persistence/matched.csv.gz',
             'history/history.csv.gz'] if full else []):
        a,b=read(folder/path),read(ref/path)
        if not a or len(a)!=len(b) or list(a[0])!=list(b[0]):raise ValueError(path+' coverage mismatch')
        head=list(a[0])
        start=head.index('discount' if 'discount' in head else 'ask')+1
        if any(x[k]!=y[k] for x,y in zip(a,b) for k in head[:start]):raise ValueError(path+' different input')
        def prices(rows):return np.asarray([[r[k] for k in head[start:]] for r in rows],float)
        x,y=prices(a),prices(b)
        if not np.isfinite(x).all():raise ValueError('Non-finite prediction')
        print(path,len(x),'max |delta|',float(np.max(abs(x-y))))
        np.testing.assert_allclose(x,y,rtol=0,atol=atol)
        if path=='main/predictions.csv.gz':
            old=[r for r in read(root/'results_v5/high/predictions.csv.gz') if r['panel'] in ('regular_replay','december_replay')]
            if len(old)!=len(a) or any(x[k]!=y[k] for x,y in zip(a,old) for k in head[:start]):
                raise ValueError('Archive population mismatch')
            diffs=[abs(float(u['legacy_'+n])-float(v[n+'_common'])) for u,v in zip(a,old)
                    for n in ('HN','HT','OneSpeed','TwoSpeed','Collapsed')]
            print('0.5 common |',len(diffs),'prices | max |delta|',max(diffs))
            if max(diffs)>atol:raise ValueError('Drift in the incumbent')
        if path.endswith('paired.csv.gz'):
            f=Path(path).parent/'decision.json'
            if json.loads((folder/f).read_bytes())!=json.loads((ref/f).read_bytes()):
                raise ValueError('Changed family decision')
    for path in ['main/metrics.csv','main/common_ci.csv','main/simultaneous.csv','pilot/metrics.csv']+(
            ['ablation/reserve/intervals.csv','ablation/rotation/intervals.csv','persistence/ci.csv','history/ci.csv'] if full else []):
        a,b=read(folder/path),read(ref/path)
        if not a or len(a)!=len(b) or list(a[0])!=list(b[0]):raise ValueError(path+' summary schema')
        for u,v in zip(a,b):
            for k,y in v.items():
                if u[k]==y:continue
                try:x=float(u[k]);t=float(y)
                except ValueError:raise ValueError(path+' changed label or decision '+k)
                if not np.isclose(x,t,rtol=0,atol=atol):raise ValueError(f'{path} changed {k}: {x} vs {t}')
    print('All requested prices, matching labels, metrics and intervals verified.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    p.add_argument('--full',action='store_true')
    p.add_argument('--atol',type=float,default=1e-6)
    args=p.parse_args()
    if not 0<=args.atol<np.inf:p.error('invalid tolerance')
    compare(args.run,args.full,args.atol)
