"""Extend the frozen 0.2 book with regular-session TXO quotes through 10 December."""
import csv
import gzip
import hashlib
import io
import json
import re
from bisect import bisect_right
from datetime import date,timedelta
from pathlib import Path

from .acquire import fetch,write_csv
from .books import ROOT
from .progress import Progress

END = "2026-12-10"
URLS = {
    "spot_202612":"https://www.twse.com.tw/rwd/en/TAIEX/MI_5MINS_HIST?date=20261201&response=json",
    "opt_202612a":"https://www.taifex.com.tw/cht/3/optDataDown?down_type=1&commodity_id=TXO&queryStartDate=2026%2F12%2F01&queryEndDate=2026%2F12%2F10",
    "holiday_2026":"https://www.twse.com.tw/rwd/en/holidaySchedule/holidaySchedule?date=20260101&response=json"}


def _rows(path):
    with gzip.open(path,"rt",encoding="utf-8",newline="") as f:
        r=csv.reader(f)
        return next(r),list(r)


def extend(cache,out,base=ROOT,quiet=False):
    cache,out,base=map(Path,(cache,out,base))
    cache.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    pg=Progress("Official December TXO and underlying files",len(URLS)+2,not quiet,"steps")
    payload={}
    for i,(key,url) in enumerate(URLS.items(),1):
        payload[key]=fetch(key,url,cache).read_bytes()
        pg.update(i,key)
    prices={d.replace("/","-"):float(r[-1].replace(",","")) for r in json.loads(payload["spot_202612"])["data"] for d in [r[0]] if d.replace("/","-")<=END}
    if END not in prices:
        raise ValueError("The official index archive is incomplete for the requested cutoff")
    excluded,extra=set(),set()
    for day,descr in json.loads(payload["holiday_2026"])["data"]:
        (extra if descr.lower() in ("market open","last trading day","first trading day") else excluded).add(day)
    days=[]
    d=date(2026,12,1)
    while d<=date(2026,12,31):
        s=d.isoformat()
        if (d.weekday()<5 and s not in excluded) or s in extra:days.append(s)
        d+=timedelta(days=1)
    official=set()
    grouped={}
    for r in csv.DictReader(io.StringIO(payload["opt_202612a"].decode("cp950"))):
        day=r["交易日期"].replace("/","-")
        if day not in prices or r["契約"].strip()!="TXO" or r["交易時段"].strip()!="一般":continue
        official.add(day)
        series=r["到期月份(週別)"].strip()
        if not re.fullmatch(r"202612(?:[WF][1-5])?",series):continue
        first=date(2026,12,1)
        weekday=4 if "F" in series else 2
        nth=int(series[-1]) if len(series)>6 else 3
        nominal=first+timedelta(days=(weekday-first.weekday())%7+7*(nth-1))
        pos=bisect_right(days,(nominal-timedelta(days=1)).isoformat())
        if pos==len(days):continue
        expiry=days[pos]
        steps=pos+1-bisect_right(days,day)
        if not 1<=steps<=5:continue
        try:
            strike=int(float(r["履約價"]))
            bid,ask=float(r["最後最佳買價"]),float(r["最後最佳賣價"])
        except ValueError:continue
        if not .84*prices[day]<=strike<=1.12*prices[day] or not 0<bid<=ask:continue
        kind=r["買賣權"].strip()
        if kind in ("賣權","買權"):
            grouped.setdefault((day,series,expiry,steps,strike),{})[kind]=(bid,ask)
    if official!=set(prices):
        raise ValueError("The option and underlying archives do not cover the same completed dates")
    bh=["date","series","expiry","steps","strike","put_bid","put_ask","call_bid","call_ask"]
    br=[[*key,*pair.get("賣權",("","")),*pair.get("買權",("",""))] for key,pair in sorted(grouped.items())]
    write_csv(out/"december_books.csv.gz",bh,br);pg.update(4)
    write_csv(out/"december_spot.csv.gz",["date","close"],[(d,prices[d]) for d in sorted(prices)])
    meta={"base_sha256":json.loads((base/"book_sources.json").read_text())["sha256"],"raw":{},
          "rows":len(br),"complete_december_dates":sorted(prices),"last":END,
          "licence":"Taiwan Open Government Data License 1.0"}
    for key,url in URLS.items():
        meta["raw"][key]={"url":url,"sha256":hashlib.sha256(payload[key]).hexdigest()}
    meta["sha256"]={n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ("december_books.csv.gz","december_spot.csv.gz")}
    (out/"december_sources.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    pg.update(5)
    return meta
