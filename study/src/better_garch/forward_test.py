"""Sealed 2027 H1 test. No new observations are opened by the release build."""
from bisect import bisect_left,bisect_right
import calendar
from datetime import date,datetime,timedelta,timezone
from functools import lru_cache
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shutil

from .acquire import fetch,write_csv
from .books import ROOT
from .cli import save
from .experiment import study
from .progress import Progress
from .robust import report
from .short_panel import FIELDS,compressed_csv

BRIDGE='2026-12-11'
FIRST='2027-01-01'
LAST='2027-06-30'
RELEASE='2027-07-01'
TZ=timezone(timedelta(hours=8))


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_lock():
    lock=json.loads((ROOT/'prospective_lock.json').read_bytes())
    base=Path(__file__).parent
    for name,sha in lock['package'].items():
        if digest(base/name)!=sha:raise ValueError('Changed registered input '+name)
    if (lock['start'],lock['end'])!=(FIRST,LAST):raise ValueError('Date drift')
    return lock


def window_closed():
    return datetime.now(TZ).date().isoformat()>=RELEASE


def links():
    out={}
    for y in (2026,2027):
        out[f'holiday_{y}']=f'https://www.twse.com.tw/rwd/en/holidaySchedule/holidaySchedule?date={y}0101&response=json'
    for y,m in [(2026,12),*((2027,m) for m in range(1,7))]:
        ym=f'{y}{m:02}';base=f'{y}%2F{m:02}%2F'
        name='spot_'+ym
        out[name]=f'https://www.twse.com.tw/rwd/en/TAIEX/MI_5MINS_HIST?date={ym}01&response=json'
        last=calendar.monthrange(y,m)[1]
        for a,b in [(1,10),(11,20),(21,last)]:
            if y==2026 and a==1:continue
            out[f'opt_{ym}_{a:02}']=('https://www.taifex.com.tw/cht/3/optDataDown?down_type=1&commodity_id=TXO'
                        f'&queryStartDate={base}{a:02}&queryEndDate={base}{b:02}')
    return out


def schedule(payload,first,last):
    closed=set();extra=set()
    for key,path in payload.items():
        if not key.startswith('holiday'):continue
        for d,descr in json.loads(path.read_bytes())['data']:
            (extra if descr.lower().strip() in ('market open','last trading day','first trading day') else closed).add(d)
    d=date.fromisoformat(first)
    days=[]
    while d.isoformat()<=last:
        s=d.isoformat()
        if (d.weekday()<5 and s not in closed) or s in extra:days.append(s)
        d+=timedelta(days=1)
    return days


def project(payload,first,last,quiet=False):
    # Include the next month for contracts still open at the end of June.
    finish=date.fromisoformat(last)+timedelta(days=32)
    days=schedule(payload,first[:7]+'-01',finish.isoformat())
    closes={}
    for key,path in sorted(payload.items()):
        if key.startswith('spot'):
            for d,*q in json.loads(path.read_bytes())['data']:
                d=d.replace('/','-')
                if first<=d<=last:closes[d]=float(q[-1].replace(',',''))
    scheduled={d for d in days if first<=d<=last}
    if set(closes)!=scheduled:
        raise ValueError('TWSE sessions differ from calendar. Inspect missing or unscheduled dates before scoring: '+str(sorted(set(closes)^scheduled)))
    @lru_cache(None)
    def expiry(s):
        if not re.fullmatch(r'20\d\d(?:0[1-9]|1[012])(?:[FW][1-5])?',s):return None
        month=date(int(s[:4]),int(s[4:6]),1)
        day=4 if 'F' in s else 2
        week=int(s[-1]) if len(s)>6 else 3
        nominal=month+timedelta(days=(day-month.weekday())%7+7*(week-1))
        if nominal.isoformat()<days[0]:return None
        j=bisect_left(days,nominal.isoformat())
        return days[j] if j<len(days) else None
    paths=[v for k,v in sorted(payload.items()) if k.startswith('opt_')]
    bar=Progress('Verify session continuity and project market quotes',len(paths),not quiet,'files')
    seen=set();books={}
    for i,path in enumerate(paths,1):
        for r in csv.DictReader(io.StringIO(path.read_bytes().decode('cp950'))):
            d=r['交易日期'].replace('/','-')
            if d not in closes or r['契約'].strip()!='TXO' or r['交易時段'].strip()!='一般':continue
            seen.add(d)
            s=r['到期月份(週別)'].strip();end=expiry(s)
            if end is None:continue
            t=bisect_right(days,end)-bisect_right(days,d)
            if not 1<=t<=5:continue
            try:k=int(float(r['履約價']));bid=float(r['最後最佳買價']);ask=float(r['最後最佳賣價'])
            except ValueError:continue
            if not 0<bid<=ask or not .84*closes[d]<=k<=1.12*closes[d]:continue
            side=r['買賣權'].strip()
            if side not in ('賣權','買權'):continue
            row=books.setdefault((d,s,end,t,k),{})
            if side in row and row[side]!=(bid,ask):raise ValueError('Conflicting quote')
            row[side]=(bid,ask)
        bar.update(i,path.name)
    if seen!=scheduled:raise ValueError('Missing TAIFEX session(s): '+str(sorted(scheduled-seen)))
    rows=[[*k,*v.get('賣權',('','')),*v.get('買權',('',''))] for k,v in sorted(books.items())]
    return closes,rows


def extend(out,quiet=False):
    if not window_closed():raise RuntimeError('Holdout not yet observable. Earliest release 2027-07-01 Taiwan time.')
    cache=out/'official'
    cache.mkdir(parents=True,exist_ok=True)
    urls=links()
    payload={}
    bar=Progress('TAIFEX and TWSE',len(urls),not quiet,'files')
    for i,(key,url) in enumerate(urls.items(),1):
        payload[key]=fetch(key,url,cache)
        bar.update(i,key)
    closes,extra=project(payload,BRIDGE,LAST,quiet)
    data=out/'projected'
    data.mkdir(exist_ok=True)
    for name in ('book_sources.json','books.csv.gz','spot_v2.csv.gz'):
        shutil.copyfile(ROOT/name,data/name)
    def base(n):
        return [list(r.values()) for r in compressed_csv(ROOT/n)]
    books='december_books.csv.gz';spot='december_spot.csv.gz'
    write_csv(data/books,FIELDS,base(books)+extra)
    write_csv(data/spot,('date','close'),base(spot)+sorted(closes.items()))
    info=dict(base_sha256=json.loads((ROOT/'book_sources.json').read_bytes())['sha256'],
              sha256={n:digest(data/n) for n in (books,spot)},
              raw={k:dict(url=urls[k],sha256=digest(p)) for k,p in payload.items()},
              bridge_start=BRIDGE,first=FIRST,last=LAST,dates=sorted(closes))
    save(data/'december_sources.json',info)
    return data


def confirm(out,backend='cpu',workers=4,quiet=False):
    lock=check_lock()
    if not window_closed():
        raise RuntimeError('2027 H1 not complete. No prospective scores before 2027-07-01 Taiwan time.')
    out=Path(out)
    if (out/'run.json').exists() or (out/'decision.json').exists():
        raise FileExistsError('Preserve the original evaluation. Use report to re-read it.')
    out.mkdir(parents=True,exist_ok=True)
    save(out/'registration.json',lock)
    root=extend(out,quiet)
    study(out,backend,workers,'prospective',root=root,quiet=quiet)
    verdict=report(out,quiet)
    from .rate_search import matched,symmetric
    matched(out/'rates',backend,workers,quiet,root=root,scope='prospective')
    symmetric(out/'shared',backend,workers,quiet,root=root,scope='prospective')
    from .mechanism import mechanism
    mechanism(out/"mechanism",backend,quiet,root=root,scope="prospective")
    return verdict
