"""Compare stored predictions from a wheel run, without importing the library."""
import argparse
import csv
import gzip
import json
import hashlib
from pathlib import Path
import numpy as np

ref=Path(__file__).resolve().parents[1]/'results_v5'


def read(path):
    with gzip.open(path,'rt',encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def key(r):
    return tuple(r[x] for x in ('date','series','strike'))


def compare(folder):
    default=Path('high/predictions.csv.gz')
    checks=[default]
    for name in ('shared','rates','mechanism','stability'):
        if (folder/name).is_dir():
            checks.extend(p.relative_to(ref) for p in sorted((ref/name).glob('*.csv.gz')))
    def checked_file(root):
        m=json.loads((root/'high'/'run.json').read_bytes())
        if m['scope']!='all' or m['version']!='0.5.0' or m['n']!=9921:raise ValueError('Wrong run')
        if hashlib.sha256((root/default).read_bytes()).hexdigest()!=m['sha256']:raise ValueError('Checksum error')
        return m
    m=checked_file(folder)
    base=checked_file(ref)
    if m['num']!=base['num'] or m['fit_sha256']!=base['fit_sha256']:raise ValueError('Configuration drift')
    out=[]
    for i,p in enumerate(checks,1):
        expected=read(ref/p);actual=read(folder/p)
        if len(expected)!=len(actual) or list(expected[0])!=list(actual[0]):raise ValueError('Input schema or sample differs')
        fields=list(expected[0])
        j=fields.index('ask')+1
        if any(any(x[f]!=y[f] for f in fields[:j]) for x,y in zip(expected,actual)):
            raise ValueError('Quotes or pairing differ in '+str(p))
        def parse(data):
            return np.array([[float(r[k]) for k in fields[j:]] for r in data])
        a,b=map(parse,(actual,expected))
        if not np.isfinite(a).all():raise ValueError('Nonfinite output')
        mid=np.array([.5*(float(r['bid'])+float(r['ask'])) for r in expected])
        def loss(x):return np.sqrt(np.mean((x-mid[:,None])**2,axis=0))
        row=dict(file=p.as_posix(),observations=len(a),prices=int(a.size),
                 identical_bytes=(ref/p).read_bytes()==(folder/p).read_bytes(),
                 max_price_delta=float(abs(a-b).max()),max_rmse_delta=float(abs(loss(a)-loss(b)).max()))
        print(f'[{i}/{len(checks)}]',row,flush=True)
        out.append(row)
        if p==default:
            regular={key(r):r for r in actual if r['panel'] in ('regular_replay','december_replay')}
            if len(regular)!=3377:raise ValueError('Primary panel changed')
        elif p.name in ('swaps.csv.gz','high_7841.csv.gz'):
            mapping={'TT':'TwoSpeed','CC':'Collapsed'} if p.name=='swaps.csv.gz' else {n:n for n in fields[j:]}
            if len(actual)!=len(regular):raise ValueError('Different paired sample')
            delta=max(abs(float(r[k])-float(regular[key(r)][v+'_local'])) for r in actual for k,v in mapping.items())
            if delta>1.e-6:raise ValueError('Unmatched model prices across experiments: '+str(delta))
    return dict(backend=m['backend'],checks=out,max_price_delta=max(x['max_price_delta'] for x in out),
                max_rmse_delta=max(x['max_rmse_delta'] for x in out))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--atol',type=float,default=1.e-5,help='Absolute point tolerance over all model prices')
    a=p.parse_args()
    result=compare(a.directory)
    print('Maximum price discrepancy in index points',result['max_price_delta'])
    if a.directory.resolve()!=ref.resolve():
        (a.directory/'comparison.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    if result['max_price_delta']>a.atol:raise SystemExit('Detected a price difference larger than tolerance.')
