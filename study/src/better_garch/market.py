"""Separate visible instruments from permanently masked strike labels."""
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np

from .acquire import RATE, reserved
from .books import ROOT
from .progress import Progress
from .study import Book


@lru_cache(maxsize=None)
def strike_group(k):
    if reserved(k):
        return -1
    code=hashlib.sha256(f"BG2-development|{int(k)}".encode("ascii")).digest()
    return int.from_bytes(code[:4],"big")%4


@dataclass(frozen=True)
class Observations:
    strike: np.ndarray
    bid: np.ndarray
    ask: np.ndarray

    @property
    def mid(self):
        return (self.bid+self.ask)*.5

    def __len__(self):
        return len(self.strike)


def observations(rows):
    if not rows:
        return Observations(*(np.array([],dtype=float) for _ in range(3)))
    return Observations(*np.ascontiguousarray(sorted(rows),dtype=float).T)


@dataclass
class Chain:
    day: str
    series: str
    expiry: str
    steps: int
    forward: float
    discount: float
    visible: Observations
    anchors: Observations
    targets: Observations
    measure: Book | None
    wide: Observations
    parity: Observations


def _pair(row,col):
    if not row[col+"_bid"]:
        return None
    return float(row[col+"_bid"]),float(row[col+"_ask"])


def make_chain(engine, day, series, rows, spot, fold, *, remaining_fraction=0.):
    expiry=rows[0]["expiry"]
    steps=int(rows[0]["steps"])
    disc=np.exp(-RATE*((date.fromisoformat(expiry)-date.fromisoformat(day)).days+remaining_fraction)/365)
    live,unknown,pairs=[],[],[]
    for row in rows:
        k=int(row["strike"])
        g=strike_group(k)
        if fold is not None and g<0:
            continue
        put,call=_pair(row,"put"),_pair(row,"call")
        hidden=(g<0) if fold is None else (g==fold)
        if hidden:
            if put: unknown.append((k,*put))
            continue
        live.append((k,put,call))
        if put and call and abs(k/spot-1)<=.035 and put[1]-put[0]+call[1]-call[0]<=.003*spot:
            pairs.append((abs(k-spot),k,k+(sum(call)-sum(put))/(2*disc)))
    if len(pairs)<3: return None
    forward=round(float(np.median([x[2] for x in sorted(pairs)[:9]])),8)
    disc=round(float(disc),12)
    def eligible(k,b,a):
        return .93<=k/forward<1 and a-b<=max(2.,.35*(b+a)*.5) and a<disc*k
    targets=observations([(k,b,a) for k,b,a in unknown if eligible(k,b,a)])
    fit=[]
    anchors=[]
    for k,put,call in live:
        if put and eligible(k,*put): fit.append((k,*put))
        if not .87<=k/forward<=1.052:continue
        intrinsic=disc*max(k-forward,0.)
        def usable(pair):
            if pair is None: return False
            b,a=pair
            mid=(a+b)*.5
            return (b>=0 and mid>intrinsic and mid<disc*k and
                    a-b<=min(.003*forward,max(3.,.5*(mid-intrinsic))))
        # Prefer the quoted put. A visible call fills a missing upper-wing anchor by parity.
        if usable(put): anchors.append((k,*put))
        elif k>forward and call:
            synth=(call[0]+intrinsic,call[1]+intrinsic)
            if usable(synth): anchors.append((k,*synth))
    # The wider surface sample includes the same relative spreads seen among test puts.
    # Both the direct-put and parity-assisted anchor panels omit every hidden strike.
    wide, parity = [], []
    for k,put,call in live:
        if not .87 <= k/forward <= 1.052:
            continue
        intrinsic=disc*max(k-forward,0.)
        def allowed(pair):
            if not pair:
                return False
            b,a=pair
            mid=(b+a)*.5
            return mid>intrinsic and mid<disc*k and a-b<=min(.015*forward,max(3.,.40*(mid-intrinsic)))
        synthetic=(call[0]+disc*(k-forward),call[1]+disc*(k-forward)) if call else None
        usable_put,usable_call=allowed(put),allowed(synthetic)
        if usable_put:
            wide.append((k,*put))
        elif k>forward and usable_call:
            wide.append((k,*synthetic))
        if usable_put and usable_call:
            # A forward/basis uncertainty floor prevents an apparently locked call from dominating.
            sp=max(put[1]-put[0], .00004*forward)
            sc=np.hypot(synthetic[1]-synthetic[0], .00024*forward)
            w=sp*sp/(sp*sp+sc*sc)
            mid=(1.-w)*sum(put)/2+w*sum(synthetic)/2
            half=.5*sp*sc/np.hypot(sp,sc)
            parity.append((k,mid-half,mid+half))
        elif usable_put:
            parity.append((k,*put))
        elif usable_call:
            parity.append((k,*synthetic))
    fit=observations(fit)
    meas=None
    if len(fit):
        meas=Book(day,series,expiry,steps,forward,disc,fit.strike,fit.bid,fit.ask,np.zeros(len(fit),bool))
        meas.prepare(engine)
    return Chain(day,series,expiry,steps,forward,disc,fit,observations(anchors),targets,meas,observations(wide),observations(parity))


class Market:
    def __init__(self,engine,root=ROOT,*,end,fold=None,quiet=False,development_end="2026-01-01"):
        root=Path(root)
        meta=json.loads((root/"book_sources.json").read_text())
        if fold not in (None,0,1,2,3): raise ValueError("Invalid development mask")
        if fold is not None and (end>development_end or development_end>"2026-12-01"):
            raise ValueError("Development masks cannot include a date beyond the training cutoff")
        pg=Progress("Verify data and construct disjoint books",3,not quiet,"steps")
        verify=dict(meta["sha256"])
        spotfiles=["spot_v2.csv.gz"]
        bookfiles=["books.csv.gz"]
        if end>"2026-12-01" and (root/"december_sources.json").exists():
            ext=json.loads((root/"december_sources.json").read_text())
            if ext["base_sha256"]!=verify:
                raise ValueError("December extension refers to a different base snapshot")
            verify.update(ext["sha256"])
            spotfiles.append("december_spot.csv.gz")
            bookfiles.append("december_books.csv.gz")
        for n,digest in verify.items():
            if hashlib.sha256((root/n).read_bytes()).hexdigest()!=digest:
                raise ValueError(f"Input hash mismatch: {n}")
        closes={}
        for name in spotfiles:
            with gzip.open(root/name,"rt") as f:
                closes.update({r["date"]:float(r["close"]) for r in csv.DictReader(f) if r["date"]<end})
        self.dates=sorted(closes)
        self.date_index={d:i for i,d in enumerate(self.dates)}
        self.spot=np.array([closes[d] for d in self.dates])
        self.excess=np.diff(np.log(self.spot))-RATE*np.diff(np.array(self.dates,"datetime64[D]")).astype(int)/365
        self.days=[d for d in self.dates if d>="2022"]
        pg.update(1)
        group=defaultdict(list)
        for name in bookfiles:
            with gzip.open(root/name,"rt") as f:
                for r in csv.DictReader(f):
                    if r["date"]>=end:continue
                    if fold is not None and strike_group(int(r["strike"]))<0:continue
                    group[r["date"],r["series"]].append(r)
        pg.update(2)
        self.daily=defaultdict(list)
        for (day,series),rows in sorted(group.items()):
            c=make_chain(engine,day,series,rows,closes[day],fold)
            if c is not None:self.daily[day].append(c)
        self.measures={d:min((c.measure for c in self.daily[d] if c.measure is not None),
                             key=lambda b:(b.steps,b.series),default=None) for d in self.days}
        pg.update(3,f"{len(self.days)} option sessions")
