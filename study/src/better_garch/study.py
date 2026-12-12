"""Frozen TXO design: 2022-23 fit, 2024 selection, 2025 quarterly strike holdouts."""
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import ndtr

from .acquire import RATE, reserved
from .engine import Engine, HestonNandi, Risk, array, pack
from .progress import Progress

DATA = Path(__file__).with_name("data")
SEED = 1069


@dataclass
class Book:
    date: str
    series: str
    expiry: str
    steps: int
    forward: float
    discount: float
    strike: np.ndarray
    bid: np.ndarray
    ask: np.ndarray
    hold: np.ndarray

    def prepare(self, engine):
        self.k = array(self.strike / self.forward)
        self.mid = (self.bid + self.ask) * 0.5
        self.fd = self.forward * self.discount
        self.log_iv = np.log(engine.implied_sd(self.k, self.mid/self.fd))
        allowed = np.flatnonzero(~self.hold)
        self.fit = allowed
        self.test = np.flatnonzero(self.hold)
        self.measure = np.array([], dtype=int)
        if len(allowed):
            # Equal coverage of five near-the-money buckets, deterministically deduplicated.
            targets = (.978,.984,.990,.995,.999)
            self.measure = np.unique([allowed[np.argmin(abs(self.k[allowed] - q))] for q in targets])
        if not np.isfinite(self.log_iv).all():
            raise ValueError(f"Invalid market IV on {self.date} {self.series}")


class Panel:
    def __init__(self, engine, data=DATA, quiet=False):
        data = Path(data)
        meta = json.loads((data/"sources.json").read_text(encoding="utf-8"))
        prog = Progress("Verify data and index books",4,not quiet,"steps")
        for name, digest in meta["sha256"].items():
            if hashlib.sha256((data/name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Snapshot hash mismatch: {name}")
        prog.update(1)
        with gzip.open(data/"spot.csv.gz","rt") as fp:
            rows = list(csv.DictReader(fp))
        self.dates = [r["date"] for r in rows]
        closes = np.array([float(r["close"]) for r in rows])
        self.excess = np.diff(np.log(closes))-RATE*np.diff(np.array(self.dates,"datetime64[D]")).astype(int)/365
        self.date_index = {day:i for i,day in enumerate(self.dates)}
        prog.update(2)
        books = defaultdict(list)
        with gzip.open(data/"quotes.csv.gz","rt") as fp:
            for row in csv.DictReader(fp):
                books[row["date"],row["series"]].append(row)
        self.daily = defaultdict(list)
        for (day,series), rows in sorted(books.items()):
            first = rows[0]
            def col(name): return array([float(r[name]) for r in rows])
            ks = col("strike")
            hold = col("reserved").astype(bool)
            if not np.array_equal(hold,[reserved(k) for k in ks]) or len(set(ks))!=len(ks):
                raise ValueError("Strike split or duplicate quote")
            book = Book(day,series,first["expiry"],int(first["steps"]),float(first["forward"]),
                        float(first["discount"]),ks,col("bid"),col("ask"),hold)
            book.prepare(engine)
            self.daily[day].append(book)
        self.days = [day for day in self.dates if day >= "2022-01-01"]
        self.measures = {d:min((b for b in self.daily[d] if len(b.measure)),key=lambda b:(b.steps,b.series),default=None)
                         for d in self.days}
        prog.update(4,f"{sum(len(b.k) for books in self.daily.values() for b in books):,} puts")


def decode(x):
    annual, persistence, news_share, leverage_share, equity = x
    uncond = annual**2/252
    intercept = (1-persistence)*uncond
    alpha = news_share*intercept
    return HestonNandi((1-news_share)*intercept,persistence*(1-leverage_share),
                       alpha,math.sqrt(persistence*leverage_share/alpha),equity)


def unconditional(p):
    return (p.omega+p.alpha)/(1-p.beta-p.alpha*p.gamma**2)


def physical_fit(engine, panel, quiet=False):
    n = sum(d<"2024" for d in panel.dates)-1
    returns = panel.excess[:n]
    bounds = [(.06,.60),(.50,.999),(.02,.998),(.0001,.65),(-6.,10.)]
    starts = [[.18,.94,.90,.035,1.],[.22,.98,.65,.08,3.],[.16,.85,.5,.09,0.]]
    pg = Progress("Physical Heston-Nandi likelihood",len(starts),not quiet,"starts")
    best = None
    def loss(x):
        p=decode(x)
        h = np.r_[unconditional(p),engine.variance_path(p,unconditional(p),returns)[:-1]]
        mean=(p.equity_premium-.5)*h
        return .5*np.mean(np.log(h)+(returns-mean)**2/h)
    for i,x in enumerate(starts,1):
        fit=minimize(loss,x,bounds=bounds,method="L-BFGS-B",
                     options={"maxiter":250,"ftol":1e-12})
        if np.isfinite(fit.fun) and (best is None or fit.fun<best.fun): best=fit
        pg.update(i,f"negative log likelihood {fit.fun:.6f}")
    if best is None: raise RuntimeError("HN physical fit failed")
    return decode(best.x)


def rescale(p, factor):
    return replace(p,omega=p.omega*factor,alpha=p.alpha*factor,gamma=p.gamma/math.sqrt(factor))


def history(engine,panel,p):
    return np.r_[unconditional(p),engine.variance_path(p,unconditional(p),panel.excess)]


@dataclass(frozen=True)
class Spec:
    physical_scale: float
    risk: Risk
    error_sd: float = .24
    error_corr: float = .55
    physical_override: HestonNandi | None = None


def physical_for(base, spec):
    return spec.physical_override or rescale(base,spec.physical_scale)


def from_dict(obj):
    override=obj.get("physical_override")
    return Spec(obj["physical_scale"],Risk(**obj["risk"]),obj["error_sd"],obj["error_corr"],
                HestonNandi(**override) if override else None)


def advance(engine, params, risk, spec, book, paths, seed):
    idx = book.measure
    k = array(book.k[idx])
    if risk.slow_noise + risk.fast_noise <= 0.:
        return 0.
    w = risk.fast_noise/(risk.fast_noise+risk.slow_noise)
    eps = .012
    curves=[]
    for sign in (-1.,1.):
        a = params.copy()
        a[7] += sign*eps*w
        a[8] += sign*eps*(1-w)
        puts = engine._price(a,book.steps,k,paths,seed)
        curves.append(np.log(engine.implied_sd(k,puts)))
    grad=(curves[1]-curves[0])/(2*eps)
    error=book.log_iv[idx]-.5*(curves[0]+curves[1])
    # Equicorrelated Gaussian log-IV observations. Annualization cancels in the residual.
    n=len(grad)
    rho=spec.error_corr
    adjust=rho/(1-rho+n*rho)
    invgrad=(grad-adjust*grad.sum())/(1-rho)
    info=float(grad@invgrad)
    if not np.isfinite(info) or info<=0:
        raise FloatingPointError("Unusable log-IV score")
    return float(invgrad@error)/(spec.error_sd*math.sqrt(info))


def evaluate(engine,panel,base,spec,start,end,*,paths,score_paths,output=False,hold=False,
             seed=SEED,initial=None,pg=None,subset=False):
    p=physical_for(base,spec)
    risk=spec.risk
    h=history(engine,panel,p)
    fast,slow=(0.,0.) if initial is None else initial
    records=[]
    sse=0.
    n=0
    days=[d for d in panel.days if d>=start and d<end]
    for num,day in enumerate(days,1):
        if abs(risk.level+fast+slow)>7 or not np.isfinite(fast+slow):
            raise FloatingPointError("Unstable filtered variance ratio")
        a=pack(p,risk,h[panel.date_index[day]],fast,slow)
        for b in panel.daily[day]:
            ids=b.test if hold else (b.measure if subset else b.fit)
            if not len(ids): continue
            prices=b.fd*engine._price(a,b.steps,array(b.k[ids]),paths,seed)
            if not np.isfinite(prices).all(): raise FloatingPointError("Nonfinite model price")
            errors=prices-b.mid[ids]
            sse+=float(errors@errors)
            n+=len(ids)
            if output:
                records.extend((b.date,b.series,b.expiry,b.steps,int(b.strike[j]),float(b.forward),float(b.bid[j]),
                                float(b.ask[j]),float(price)) for j,price in zip(ids,prices))
        measure=panel.measures[day]
        score=advance(engine,a,risk,spec,measure,score_paths,seed) if measure is not None else 0.
        fast=risk.fast_persistence*fast+risk.fast_noise*score
        slow=risk.slow_persistence*slow+risk.slow_noise*score
        if pg: pg.update(num,day)
    return math.sqrt(sse/n) if n else math.nan,(fast,slow),records


def training_level(engine,panel,p):
    h=history(engine,panel,p)
    values=[]
    for day in panel.days:
        if day>="2024": break
        b=panel.measures[day]
        if b is not None:
            i=b.measure[-1]
            values.append(2*b.log_iv[i]-math.log(b.steps*h[panel.date_index[day]]))
    return float(np.median(values))


def mixture_shapes(panel, quiet):
    ks, ys, multipliers, group_sd, anchors = [], [], [], [], []
    for day in panel.days:
        if day>="2024": break
        for b in panel.daily[day]:
            if b.steps!=1 or len(b.fit)<4: continue
            j=b.fit[-1]
            anchors.append((b.k[j],b.mid[j]/b.fd))
            ks.extend(b.k[b.fit]); ys.extend(b.mid[b.fit]/b.fd)
            multipliers.extend([b.fd]*len(b.fit));group_sd.extend([len(anchors)-1]*len(b.fit))
    ks,ys,fd,ids=np.array(ks),np.array(ys),np.array(multipliers),np.array(group_sd)
    anchor_k,anchor_p=np.array(anchors).T
    def put(k,sd,p,d,s):
        scale=math.sqrt(1-p+p*s*s+p*(1-p)*d*d)
        m0,m1=p*d/scale,-(1-p)*d/scale
        a0,a1=sd/scale,sd*s/scale
        e0,e1=np.exp(sd*m0+.5*a0**2),np.exp(sd*m1+.5*a1**2)
        mgf=(1-p)*e0+p*e1
        def component(f,a):
            d1=np.log(f/k)/a+.5*a
            return k*ndtr(a-d1)-f*ndtr(-d1)
        return (1-p)*component(e0/mgf,a0)+p*component(e1/mgf,a1)
    grid=[(p,d,s) for p in (.04,.09,.18,.30) for d in (1.,2.,3.,4.) for s in (1.,1.6,2.4,3.3)]
    pg=Progress("Fit one-day downside mixture",len(grid),not quiet,"shapes")
    out=[]
    for i,(p,d,s) in enumerate(grid,1):
        low=np.full(len(anchors),.00001); high=np.full(len(anchors),.35)
        for _ in range(30):
            mid=.5*(low+high)
            take=put(anchor_k,mid,p,d,s)<anchor_p
            low=np.where(take,mid,low);high=np.where(take,high,mid)
        fitted=.5*(low+high)
        loss=np.mean((fd*(put(ks,fitted[ids],p,d,s)-ys))**2)
        out.append((float(loss),p,d,s))
        pg.update(i)
    out.sort()
    return out


def select(engine,panel,base,name,specs,quiet,shortlist=6):
    unique=list(dict.fromkeys(specs))
    pg=Progress("2022-23 fit "+name,len(unique),not quiet,"candidates")
    trained=[]
    for i,sp in enumerate(unique,1):
        try:
            loss,state,_=evaluate(engine,panel,base,sp,"2022","2024",paths=64,score_paths=64,subset=False)
            if np.isfinite(loss): trained.append((loss,i,sp,state))
        except (FloatingPointError,OverflowError):
            pass
        pg.update(i, f"best RMSE {min((s[0] for s in trained),default=math.inf):.3f}")
    if not trained: raise RuntimeError("All fits invalid for "+name)
    trained.sort(key=lambda s:s[:2])
    shortlist=min(shortlist,len(trained))
    pg=Progress("2024 selection "+name,shortlist,not quiet,"finalists")
    judged=[]
    for j,(loss,i,sp,state) in enumerate(trained[:shortlist],1):
        try:
            val,_,_=evaluate(engine,panel,base,sp,"2024","2025",paths=256,score_paths=128,initial=state)
            if np.isfinite(val): judged.append((val,i,sp,loss))
        except (FloatingPointError,OverflowError):
            pass
        pg.update(j)
    if not judged: raise RuntimeError("All validation fits invalid for "+name)
    judged.sort(key=lambda s:s[:2])
    winner=judged[0][2]
    result={"attempted":len(unique),"valid_training":len(trained),
            "fit_candidates":[{"id":i,"rmse_calibration_strikes":loss,"spec":asdict(s)} for loss,i,s,_ in trained],
            "validation":[{"id":i,"rmse":val,"training_rmse":loss} for val,i,_,loss in judged],
            "selected_id":judged[0][1],"validation_rmse":judged[0][0],"spec":asdict(winner)}
    return winner,result


def refine(engine,panel,base,name,templates,quiet):
    # Use options dated before 2024 for every continuous optimization.
    if name=="HN":
        p=physical_for(base,templates[0])
        v=unconditional(p)
        persistence=p.beta+p.alpha*p.gamma**2
        x0=[math.sqrt(252*v),persistence,p.alpha/(p.omega+p.alpha),1-p.beta/persistence,p.equity_premium]
        bounds=[(.055,.6),(.5,.9995),(.005,.999),(.0001,.75),(-6.,10.)]
        def to_spec(x): return Spec(1.,Risk(),physical_override=decode(x))
    else:
        sp=templates[0]
        r=sp.risk
        x0=[r.level,r.fast_persistence,r.fast_noise,sp.error_sd,sp.error_corr]
        bounds=[(-2.,2.),(.05,.997),(.008,.65),(.07,.80),(.02,.96)]
        def to_spec(x):
            return replace(sp,risk=replace(r,level=x[0],fast_persistence=x[1],fast_noise=x[2]),
                           error_sd=x[3],error_corr=x[4])
    budget=125 if name=="HN" else 100
    pg=Progress("Continuous price calibration "+name,budget,not quiet,"evaluations (budget)")
    tested=[]
    def objective(x):
        candidate=to_spec(x)
        try:
            val,_,_=evaluate(engine,panel,base,candidate,"2022","2024",paths=64,score_paths=64)
            if not np.isfinite(val): val=1e8
        except (FloatingPointError,OverflowError):
            val=1e8
        tested.append((val,candidate))
        pg.update(len(tested),f"price RMSE {val:.3f}")
        return val
    minimize(objective,x0,method="Powell",bounds=bounds,
             options={"maxfev":budget,"xtol":.013,"ftol":.0005})
    if len(tested)<budget and not quiet:
        print(f"{name} optimizer finished after {len(tested)} evaluations.",flush=True)
    good=[s for loss,s in sorted(tested,key=lambda v:v[0]) if loss<1e8]
    return list(dict.fromkeys(templates+good[::max(1,len(good)//6)][:6]))


def fit(engine,panel,quiet=False):
    p=physical_fit(engine,panel,quiet)
    hn,hn_info=select(engine,panel,p,"Heston-Nandi",[Spec(s,Risk()) for s in (.72,.90,1.,1.18,1.40,1.70,2.)],quiet,7)
    hn,hn_polished=select(engine,panel,p,"Heston-Nandi refinements",
                          refine(engine,panel,p,"HN",[hn],quiet),quiet,8)
    hn_polished["variance_scale_search"]=hn_info
    hn_info=hn_polished
    center=training_level(engine,panel,p)
    ht_specs=[]
    for phys_template in dict.fromkeys([Spec(1.,Risk()),hn]):
        scale=phys_template.physical_scale
        override=phys_template.physical_override
        level=training_level(engine,panel,physical_for(p,phys_template))
        for phi in (.40,.68,.90,.985):
            for noise in (.065,.15,.25,.40):
                for offset in (-.20,.14):
                    ht_specs.append(Spec(scale,Risk(level+offset,phi,fast_noise=noise),physical_override=override))
        # Profile alternative measurement correlations/scales on the same training sample.
        for error,corr in ((.16,.35),(.30,.80)):
            for phi in (.88,.98):
                ht_specs.append(Spec(scale,Risk(level,phi,fast_noise=.15),error,corr,override))
    ht,ht_info=select(engine,panel,p,"Hansen-Tong DHNG",ht_specs,quiet,8)
    ht,ht_polished=select(engine,panel,p,"DHNG refinements",
                          refine(engine,panel,p,"HT",[ht],quiet),quiet,8)
    ht_polished["initial_search"]=ht_info
    ht_info=ht_polished
    shapes=mixture_shapes(panel,quiet)
    family=[]
    used=set()
    for _,prob,shift,stress in shapes:
        if prob not in used:
            family.append((prob,shift,stress));used.add(prob)
    def candidates(dual,mixture):
        bag=[]
        for prob,shift,stress in family if mixture else [(0.,0.,1.)]:
            for bump in ((.04,.24) if mixture else (0.,)):
                if dual:
                    for fast_phi,slow_phi,fast_share in ((.50,.965,.55),(.74,.987,.70),(.90,.995,.40)):
                        for multiplier in (.80,1.25):
                            noise=ht.risk.fast_noise*multiplier
                            r=Risk(ht.risk.level+bump,fast_phi,slow_phi,noise*fast_share,noise*(1-fast_share),prob,shift,stress)
                            bag.append(replace(ht,risk=r))
                else:
                    r=replace(ht.risk,level=ht.risk.level+bump,stress_probability=prob,stress_shift=shift,stress_scale=stress)
                    bag.append(replace(ht,risk=r))
        return bag
    dual,dual_info=select(engine,panel,p,"two speeds only",candidates(True,False),quiet,4)
    mix,mix_info=select(engine,panel,p,"downside mixture only",candidates(False,True),quiet,5)
    both,both_info=select(engine,panel,p,"Better-GARCH",candidates(True,True),quiet,8)
    return {"version":1,"physical":asdict(p),"fit_returns_through":"2023-12-31","selected_through":"2024-12-31",
            "sample":"2025-01-01 to 2025-12-31","initial_log_vrr_target":center,
            "shapes_by_one_step_train_price_mse":shapes,
            "models":{"HN":hn_info,"HT":ht_info,"TwoSpeed":dual_info,"Mixture":mix_info,"Better":both_info}}


def metric(matrix):
    return np.sqrt(np.mean(matrix**2,axis=0))


def block_intervals(dates, errors, n_boot, quiet):
    days,inverse=np.unique(dates,return_inverse=True)
    counts=np.bincount(inverse)
    sums=np.stack([np.bincount(inverse,weights=errors[:,j]**2) for j in range(errors.shape[1])],axis=1)
    n=len(days)
    rng=np.random.default_rng(2451)
    result=[]
    progress=Progress("Paired 5-session block bootstrap",n_boot,not quiet,"replicates")
    for offset in range(0,n_boot,100):
        draws=rng.integers(0,n,size=(min(100,n_boot-offset),math.ceil(n/5)))
        ix=((draws[:,:,None]+np.arange(5))%n).reshape(len(draws),-1)[:,:n]
        rmse=np.sqrt(sums[ix].sum(axis=1)/counts[ix].sum(axis=1)[:,None])
        result.append(100*(1-rmse[:,-1,None]/rmse[:,:2]))
        progress.update(min(n_boot,offset+100))
    return np.quantile(np.vstack(result),[.025,.975],axis=0).T.tolist()


def summarize(records,out,quiet):
    models=list(records)
    first=records[models[0]]
    for name in models[1:]:
        if [r[:-1] for r in records[name]]!=[r[:-1] for r in first]:
            raise RuntimeError("Unpaired model predictions")
    if not first: raise ValueError("Empty held-out sample")
    dates=np.array([r[0] for r in first])
    steps=np.array([r[3] for r in first])
    bid=np.array([r[6] for r in first]);ask=np.array([r[7] for r in first])
    matrix=np.array([[r[-1] for r in records[name]] for name in models]).T
    errors=matrix-(bid+ask)[:,None]/2
    masks={"All":np.ones(len(first),bool)}
    for q in range(4):
        months=np.array([int(d[5:7]) for d in dates])
        masks["2025Q"+str(q+1)]=((months-1)//3==q)
    masks["1 session"]=steps==1;masks["2-5 sessions"]=steps>1
    summary={}
    for k,mask in masks.items():
        if not np.any(mask): continue
        rmse=metric(errors[mask])
        summary[k]={"n":int(mask.sum()),"sessions":len(np.unique(dates[mask])),
                    "rmse":dict(zip(models,map(float,rmse))),
                    "inside_pct":dict(zip(models,map(float,100*np.mean((matrix[mask]>=bid[mask,None])&(matrix[mask]<=ask[mask,None]),axis=0)))),
                    "gain_pct":{name:float(100*(1-rmse[-1]/rmse[i])) for i,name in enumerate(models[:2])}}
    ci=block_intervals(dates,errors,2000,quiet)
    summary["All"]["paired_gain_CI95_pct"]={models[i]:v for i,v in enumerate(ci)}
    out=Path(out)
    from .acquire import write_csv
    write_csv(out/"predictions.csv.gz",["date","series","expiry","steps","strike","forward","bid","ask"]+models,
              (list(r[:-1])+list(prices) for r,prices in zip(first,matrix)))
    return summary


def run(engine,panel,chosen,out,paths=2048,score_paths=256,seed=SEED,quiet=False):
    p=HestonNandi(**chosen["physical"])
    records={}
    for name,model in chosen["models"].items():
        sp=from_dict(model["spec"])
        warm=Progress("Filter 2022-24 "+name,sum(d<"2025" for d in panel.days),not quiet,"sessions")
        # Only state updates matter during the warm-up.
        fast=slow=0.
        phys=physical_for(p,sp)
        h=history(engine,panel,phys)
        for i,d in enumerate((d for d in panel.days if d<"2025"),1):
            b=panel.measures[d]
            a=pack(phys,sp.risk,h[panel.date_index[d]],fast,slow)
            score=advance(engine,a,sp.risk,sp,b,score_paths,seed) if b is not None else 0.
            fast=sp.risk.fast_persistence*fast+sp.risk.fast_noise*score
            slow=sp.risk.slow_persistence*slow+sp.risk.slow_noise*score
            warm.update(i,d)
        pg=Progress("2025 held-out pricing "+name,sum(d>="2025" for d in panel.days),not quiet,"sessions")
        _,_,records[name]=evaluate(engine,panel,p,sp,"2025","2026",paths=paths,score_paths=score_paths,
                                   seed=seed,initial=(fast,slow),output=True,hold=True,pg=pg)
    info=summarize(records,out,quiet)
    return {"price_unit":"TAIEX index points","paths":paths,"score_paths":score_paths,"seed":seed,
            "backend":engine.name,"segments":info}
