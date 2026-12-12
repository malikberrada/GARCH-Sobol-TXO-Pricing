"""Secondary transfer test using a different trading session in the TAIFEX archives."""
import csv
import gzip
import hashlib
import io
import json
import re
from bisect import bisect_left,bisect_right
from collections import defaultdict
from datetime import date,timedelta
from pathlib import Path

from .acquire import fetch,write_csv
from .books import ROOT,book_sources
from .market import make_chain
from .progress import Progress

LAST="2026-11-30"


def build_night(cache,out,base=ROOT,quiet=False):
    cache,out,base=map(Path,(cache,out,base))
    cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    with gzip.open(base/"spot_v2.csv.gz","rt") as f:
        spot={r["date"]:float(r["close"]) for r in csv.DictReader(f)}
    dates=sorted(spot)
    previous={d:p for p,d in zip(dates,dates[1:]) if d.startswith("2026") and d<=LAST and
              (date.fromisoformat(d)-date.fromisoformat(p)).days==1}
    urls=book_sources()
    holiday=fetch("holiday_2026",urls["holiday_2026"],cache).read_bytes()
    excluded,extra=set(),set()
    for day,descr in json.loads(holiday)["data"]:
        (extra if descr.lower() in ("market open","last trading day","first trading day") else excluded).add(day)
    schedule=[]
    day=date(2026,1,1)
    while day.year==2026:
        s=day.isoformat()
        if (day.weekday()<5 and s not in excluded) or s in extra:schedule.append(s)
        day+=timedelta(days=1)
    pieces=sorted(k for k in urls if k.startswith("opt_2026"))
    pg=Progress("Project independent after-hours TXO sessions",len(pieces),not quiet,"files")
    rows=[];sources={}
    for i,key in enumerate(pieces,1):
        raw=fetch(key,urls[key],cache).read_bytes()
        sources[key]={"url":urls[key],"sha256":hashlib.sha256(raw).hexdigest()}
        grouped={}
        for r in csv.DictReader(io.StringIO(raw.decode("cp950"))):
            if r["契約"].strip()!="TXO" or r["交易時段"].strip()!="盤後":continue
            d=r["交易日期"].replace("/","-")
            if d not in previous:continue
            series=r["到期月份(週別)"].strip()
            if not re.fullmatch(r"2026(?:0[1-9]|1[012])(?:[WF][1-5])?",series):continue
            first=date(2026,int(series[4:6]),1)
            weekday=4 if "F" in series else 2
            nth=int(series[-1]) if len(series)>6 else 3
            nominal=first+timedelta(days=(weekday-first.weekday())%7+7*(nth-1))
            ei=bisect_left(schedule,nominal.isoformat())
            if ei>=len(schedule):continue
            expiry=schedule[ei]
            steps=bisect_right(schedule,expiry)-bisect_left(schedule,d)
            if not 1<=steps<=5:continue
            try:
                strike=int(float(r["履約價"]));b=float(r["最後最佳買價"]);a=float(r["最後最佳賣價"])
            except ValueError:continue
            lastspot=spot[previous[d]]
            if not 0<b<=a or not .84*lastspot<=strike<=1.12*lastspot:continue
            kind=r["買賣權"].strip()
            if kind in ("賣權","買權"):grouped.setdefault((d,series,expiry,steps,strike),{})[kind]=(b,a)
        rows.extend([*k,*p.get("賣權",("","")),*p.get("買權",("",""))] for k,p in sorted(grouped.items()))
        pg.update(i,key)
    path=out/"night.csv.gz"
    write_csv(path,["date","series","expiry","steps","strike","put_bid","put_ask","call_bid","call_ask"],rows)
    meta={"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"sources":sources,"rows":len(rows),
          "period":["2026-01-01","2026-12-01"],"previous_consecutive_dates_only":True,
          "licence":"Taiwan Open Government Data License 1.0"}
    (out/"night_sources.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    return meta


def night_chains(engine,market,root=ROOT):
    root=Path(root)
    path=root/"night.csv.gz"
    if hashlib.sha256(path.read_bytes()).hexdigest()!=json.loads((root/"night_sources.json").read_text())["sha256"]:
        raise ValueError("After-hours data hash mismatch")
    grouped=defaultdict(list)
    with gzip.open(path,"rt") as f:
        for r in csv.DictReader(f):grouped[r["date"],r["series"]].append(r)
    for (d,series),rows in sorted(grouped.items()):
        i=market.date_index[d]
        prev=market.dates[i-1]
        if (date.fromisoformat(d)-date.fromisoformat(prev)).days!=1:raise ValueError("Ambiguous night close")
        chain=make_chain(engine,d,series,rows,market.spot[i-1],None,remaining_fraction=8.5/24)
        if chain is not None and len(chain.targets):yield prev,chain
