"""A single, subsequent TXO trading date. Descriptive only."""
import csv
import io
import json
import hashlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from .acquire import write_csv,fetch
from .books import ROOT
from .short_panel import compressed_csv,FIELDS
from .market import make_chain
from .convergence import write_table

DAY='2026-12-11'
ASOF='2026-12-10'
URL='https://www.taifex.com.tw/cht/3/optDataDown?down_type=1&commodity_id=TXO&queryStartDate=2026%2F12%2F11&queryEndDate=2026%2F12%2F11'
# Scheduled expiries up to five sessions including the next regular close.
TERMS={'202612F2':('2026-12-11',1),'202612':('2026-12-16',4)}


def extract(payload,out):
    spot={r['date']:float(r['close']) for r in compressed_csv(ROOT/'december_spot.csv.gz')}[ASOF]
    grouped={}
    for row in csv.DictReader(io.StringIO(payload.decode('cp950'))):
        if (row['交易日期'].replace('/','-')!=DAY or row['契約'].strip()!='TXO'
            or row['交易時段'].strip()!='盤後'):continue
        series=row['到期月份(週別)'].strip()
        if series not in TERMS:continue
        try:k=int(float(row['履約價']));b=float(row['最後最佳買價']);a=float(row['最後最佳賣價'])
        except ValueError:continue
        if not (0<b<=a and .84*spot<=k<=1.12*spot):continue
        side=row['買賣權'].strip()
        if side not in ('買權','賣權'):continue
        ex,t=TERMS[series]
        grouped.setdefault((DAY,series,ex,t,k),{})[side]=(b,a)
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    file=out/'pilot_night.csv.gz'
    write_csv(file,FIELDS,([*key,*v.get('賣權',('','')),*v.get('買權',('',''))] for key,v in sorted(grouped.items())))
    meta=dict(day=DAY,asof=ASOF,source=URL,sha256_raw=hashlib.sha256(payload).hexdigest(),
         sha256=hashlib.sha256(file.read_bytes()).hexdigest(),rows=len(grouped),
         licence='Taiwan Open Government Data License 1.0')
    (out/'pilot_sources.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    return meta


def night(engine,market,root):
    root=Path(root)
    p=root/'pilot_night.csv.gz'
    if hashlib.sha256(p.read_bytes()).hexdigest()!=json.loads((root/'pilot_sources.json').read_bytes())['sha256']:
        raise ValueError('Input checksum')
    books=defaultdict(list)
    for r in compressed_csv(p):
        if r['date']!=DAY:raise ValueError('Pilot date')
        books[r['series']].append(r)
    for series,rows in sorted(books.items()):
        c=make_chain(engine,DAY,series,rows,market.spot[market.date_index[ASOF]],None,remaining_fraction=8.5/24)
        if c is not None and len(c.targets):yield ASOF,c


def run_pilot(out,backend='cpu',workers=4,quiet=False):
    from .experiment import MODELS, MODES,study
    from .robust import validate
    from .cli import save
    from .stratified import Stratified
    from .market import Market,strike_group
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    with Stratified(backend) as e:
        m=Market(e,ROOT,end=DAY,quiet=True)
        available=list(night(e,m,ROOT))
        spot=m.spot[m.date_index[ASOF]]
        counts={s:0 for s in TERMS}
        for r in compressed_csv(ROOT/'pilot_night.csv.gz'):
            k=int(r['strike'])
            if strike_group(k)<0 or not r['put_bid'] or not r['call_bid']:continue
            spread=sum(float(r[c+'_ask'])-float(r[c+'_bid']) for c in ('put','call'))
            if abs(k/spot-1)<=.035 and spread<=.003*spot:counts[r['series']]+=1
        info=dict(day=DAY,asof=ASOF,eligible_pairs=counts,minimum_pairs=3,
                  eligible_series=len(available),targets=sum(len(c.targets) for _,c in available))
        save(out/'eligibility.json',info)
        if not available:return info
    study(out,backend,workers,scope='pilot',quiet=quiet)
    rows=list(compressed_csv(Path(out)/'predictions.csv.gz'))
    validate(rows)
    table=[]
    for model in MODELS:
        for mode in MODES:
            e=np.array([float(r[model+'_'+mode])-.5*(float(r['bid'])+float(r['ask'])) for r in rows])
            table.append(dict(day=DAY,asof=ASOF,quotes=len(e),dates=1,model=model,mode=mode,
                              rmse=np.sqrt(np.mean(e**2)),mae=np.mean(abs(e))))
    write_table(Path(out)/'metrics.csv',table)
    return table
