"""Two-sided TXO books for disjoint-strike calibration and blind 2026 evaluation."""
import calendar
import csv
import gzip
import hashlib
import io
import json
from bisect import bisect_right
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

from .acquire import fetch, parse_cal, sources, write_csv
from .progress import Progress

ROOT = Path(__file__).with_name("data")
LAST = "2026-11-30"


def book_sources():
    urls = sources()
    for m in range(1, 12):
        ym = f"2026{m:02}"
        base = f"2026%2F{m:02}%2F"
        last = calendar.monthrange(2026, m)[1]
        urls["spot_" + ym] = f"https://www.twse.com.tw/rwd/en/TAIEX/MI_5MINS_HIST?date={ym}01&response=json"
        segments = (("x",1,12),("y",13,28)) if m==2 else (("a",1,10),("b",11,20),("c",21,last))
        for letter, start, end in segments:
            urls["opt_"+ym+letter]=("https://www.taifex.com.tw/cht/3/optDataDown?down_type=1&commodity_id=TXO"
                                     f"&queryStartDate={base}{start:02}&queryEndDate={base}{end:02}")
        if m in (4,7,10):
            urls["cal_" + ym] = ("https://www.taifex.com.tw/enl/eng5/optIndxFSP?commodityIds=2"
                f"&start_year=2026&start_month={m:02}&end_year=2026&end_month={m+2:02}")
    return urls


def collect(cache, quiet=False):
    cache = Path(cache)
    cache.mkdir(parents=True,exist_ok=True)
    urls = book_sources()
    pg=Progress("TAIFEX / TWSE",len(urls),not quiet,"files")
    with ThreadPoolExecutor(max_workers=5) as pool:
        todo={pool.submit(fetch,k,u,cache):k for k,u in urls.items()}
        for i,t in enumerate(as_completed(todo),1):
            t.result()
            pg.update(i,todo[t])
    return urls


def build_books(cache, out=ROOT, quiet=False):
    cache,out=Path(cache),Path(out)
    out.mkdir(parents=True,exist_ok=True)
    urls=collect(cache,quiet)
    closes,dates={},{}
    excluded,extra=set(),set()
    hashes={}
    for key,url in sorted(urls.items()):
        raw=(cache/(key+".raw")).read_bytes()
        hashes[key]={"url":url,"sha256":hashlib.sha256(raw).hexdigest()}
        if key.startswith("spot"):
            for fields in json.loads(raw)["data"]:
                closes[fields[0].replace("/","-")]=float(fields[-1].replace(",",""))
        elif key.startswith("cal"):
            dates.update(parse_cal(raw))
        elif key.startswith("holiday"):
            for d,desc in json.loads(raw)["data"]:
                (extra if desc.lower() in ("market open","last trading day","first trading day") else excluded).add(d)
    curr=date(2022,1,1)
    scheduled=[]
    while curr<=date(2026,12,31):
        iso=curr.isoformat()
        if (curr.weekday()<5 and iso not in excluded) or iso in extra: scheduled.append(iso)
        curr+=timedelta(days=1)
    expiry={}
    for series in dates:
        first=date(int(series[:4]),int(series[4:6]),1)
        weekday=4 if "F" in series else 2
        nth=int(series[-1]) if len(series)>6 else 3
        proposed=first+timedelta(days=(weekday-first.weekday())%7+7*(nth-1))
        pos=bisect_right(scheduled,(proposed-timedelta(days=1)).isoformat())
        if pos<len(scheduled): expiry[series]=scheduled[pos]
    pieces=sorted(k for k in urls if k.startswith("opt"))
    rows=[]
    pg=Progress("Project regular-session TXO two-sided books",len(pieces),not quiet,"files")
    for n,key in enumerate(pieces,1):
        raw=(cache/(key+".raw")).read_bytes().decode("cp950")
        groups=defaultdict(dict)
        for r in csv.DictReader(io.StringIO(raw)):
            if r["契約"].strip()!="TXO" or r["交易時段"].strip()!="一般":continue
            d=r["交易日期"].replace("/","-")
            if d>LAST or d not in closes: continue
            s=r["到期月份(週別)"].strip()
            if s not in expiry: continue
            e=expiry[s]
            steps=bisect_right(scheduled,e)-bisect_right(scheduled,d)
            if not 1<=steps<=5: continue
            try:
                k=int(float(r["履約價"]))
                bid,ask=map(float,(r["最後最佳買價"],r["最後最佳賣價"]))
            except ValueError:continue
            if not .84*closes[d]<=k<=1.12*closes[d] or not 0<bid<=ask:continue
            side=r["買賣權"].strip()
            if side not in ("賣權","買權"):continue
            groups[d,s,e,steps,k][side]=(bid,ask)
        for (d,s,e,steps,k),v in sorted(groups.items()):
            rows.append((d,s,e,steps,k,*v.get("賣權",("","")),*v.get("買權",("",""))))
        pg.update(n,key)
    write_csv(out/"books.csv.gz",["date","series","expiry","steps","strike","put_bid","put_ask","call_bid","call_ask"],rows)
    write_csv(out/"spot_v2.csv.gz",["date","close"],[(d,c) for d,c in sorted(closes.items()) if d<=LAST])
    projections={n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ("books.csv.gz","spot_v2.csv.gz")}
    (out/"book_sources.json").write_text(json.dumps({"raw":hashes,"sha256":projections,"rows":len(rows),"last":LAST,
        "license":"Taiwan Open Government Data License, version 1.0"},indent=2),encoding="utf8")
    return len(rows)
