"""Previously unscored puts and matched cohorts carried forward from 0.3."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
from dataclasses import replace
from datetime import date,timedelta
from functools import lru_cache
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

from .acquire import fetch,reserved,write_csv
from .books import ROOT,book_sources
from .december import URLS
from .market import make_chain,observations
from .night import night_chains
from .progress import Progress

COHORTS=("regular_replay","december_replay","night_replay","deep_regular","night_gap","night_december","regular_6_10")
START="2026-01-01"
END="2026-12-10"
FIELDS=("date","series","expiry","steps","strike","put_bid","put_ask","call_bid","call_ask")


def compressed_csv(path):
    with gzip.open(path,"rt",encoding="utf-8",newline="") as src:
        yield from csv.DictReader(src)


def build_extra(cache,out,base=ROOT,quiet=False):
    cache,out,base=map(Path,(cache,out,base))
    cache.mkdir(exist_ok=True,parents=True)
    out.mkdir(exist_ok=True,parents=True)
    urls=book_sources();urls.update(URLS)
    spots={r["date"]:float(r["close"]) for n in ("spot_v2.csv.gz","december_spot.csv.gz") for r in compressed_csv(base/n)}
    ds=sorted(spots)
    previous=dict(zip(ds[1:],ds))
    holiday=fetch("holiday_2026",urls["holiday_2026"],cache).read_bytes()
    closed,extra=set(),set()
    for d,label in json.loads(holiday)["data"]:
        (extra if label.lower() in ("market open","last trading day","first trading day") else closed).add(d)
    curr=date(2026,1,1);sched=[]
    while curr.year==2026:
        d=curr.isoformat()
        if (curr.weekday()<5 and d not in closed) or d in extra:sched.append(d)
        curr+=timedelta(days=1)

    @lru_cache(maxsize=None)
    def expiry(series):
        if not re.fullmatch(r"2026(?:0[1-9]|1[012])(?:[FW][1-5])?",series):return None
        first=date(2026,int(series[4:6]),1);nth=int(series[-1]) if len(series)>6 else 3
        weekday=4 if "F" in series else 2
        nominal=first+timedelta(days=(weekday-first.weekday())%7+7*(nth-1))
        index=bisect_left(sched,nominal.isoformat())
        if index<len(sched):return sched[index]

    files=sorted(k for k in urls if k.startswith("opt_2026"))
    bar=Progress("Extract new short-dated TXO books",len(files),not quiet,"official files")
    groups={};raw={}
    for i,key in enumerate(files,1):
        payload=fetch(key,urls[key],cache).read_bytes()
        raw[key]={"url":urls[key],"sha256":hashlib.sha256(payload).hexdigest()}
        for r in csv.DictReader(io.StringIO(payload.decode("cp950"))):
            d=r["交易日期"].replace("/","-")
            if not START<=d<=END or d not in previous or r["契約"].strip()!="TXO":continue
            series=r["到期月份(週別)"].strip();ex=expiry(series)
            if ex is None:continue
            session=r["交易時段"].strip()
            steps=bisect_right(sched,ex)-bisect_right(sched,d)
            if session=="一般":
                if not 6<=steps<=10:continue
                cohort="regular_6_10";spot=spots[d]
            elif session=="盤後":
                steps+=1
                gap=(date.fromisoformat(d)-date.fromisoformat(previous[d])).days
                if not 1<=steps<=5 or (d<"2026-12" and gap<=1):continue
                cohort="night_december" if d>="2026-12" else "night_gap"
                spot=spots[previous[d]]
            else:continue
            try:k=int(float(r["履約價"]));bid=float(r["最後最佳買價"]);ask=float(r["最後最佳賣價"])
            except ValueError:continue
            if not 0<bid<=ask or not .84*spot<=k<=1.12*spot:continue
            side=r["買賣權"].strip()
            if side in ("賣權","買權"):
                groups.setdefault((cohort,d,series,ex,steps,k),{})[side]=(bid,ask)
        bar.update(i,key)
    rows=([*key,*v.get("賣權",("","")),*v.get("買權",("",""))] for key,v in sorted(groups.items()))
    path=out/"component_extra.csv.gz"
    write_csv(path,("cohort",*FIELDS),rows)
    meta={"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"raw":raw,
          "calendar_sha256":hashlib.sha256(holiday).hexdigest(),"rows":len(groups),"end":END,
          "licence":"Taiwan Open Government Data License 1.0"}
    (out/"component_sources.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    return meta


def _deep_targets(market,root):
    books={(d,c.series):c for d in market.days if d>=START for c in market.daily[d]}
    outs=defaultdict(list)
    for filename in ("books.csv.gz","december_books.csv.gz"):
        for r in compressed_csv(root/filename):
            key=r["date"],r["series"]
            if key not in books or not r["put_bid"]:continue
            c=books[key];k=int(r["strike"])
            if not reserved(k) or not .88<=k/c.forward<.93:continue
            b,a=float(r["put_bid"]),float(r["put_ask"])
            if 0<b<=a<c.discount*k and a-b<=max(2.,.35*(a+b)/2):outs[key].append((k,b,a))
    return [(d,replace(books[d,s],targets=observations(rows))) for (d,s),rows in sorted(outs.items())]


def panels(engine,market,root=ROOT,cohorts=COHORTS,include_empty=False):
    root=Path(root);out={n:[] for n in cohorts}
    for d in market.days:
        if not START<=d<=END:continue
        name="december_replay" if d>="2026-12" else "regular_replay"
        if name in out:out[name].extend((d,c) for c in market.daily[d] if len(c.targets))
    if "night_replay" in out:out["night_replay"]=list(night_chains(engine,market,root))
    if "deep_regular" in out:out["deep_regular"]=_deep_targets(market,root)
    extras=set(cohorts)&{"night_gap","night_december","regular_6_10"}
    if extras:
        path=root/"component_extra.csv.gz"
        manifest=json.loads((root/"component_sources.json").read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest["sha256"]:
            raise ValueError("New exchange book checksum mismatch")
        raw=defaultdict(list)
        for r in compressed_csv(path):
            if r["cohort"] in extras:raw[r["cohort"],r["date"],r["series"]].append(r)
        for (label,d,series),rows in sorted(raw.items()):
            if d not in market.date_index:continue
            i=market.date_index[d]
            overnight=label.startswith("night")
            prev=market.dates[i-1] if overnight else d
            gap=(date.fromisoformat(d)-date.fromisoformat(prev)).days
            # Book label is the following regular date. A Friday night closes Saturday morning.
            fraction=float(gap-1)+8.5/24 if overnight else 0.
            c=make_chain(engine,d,series,rows,market.spot[i-int(overnight)],None,remaining_fraction=fraction)
            if c is not None and (include_empty or len(c.targets)):out[label].append((prev,c))
    return out
