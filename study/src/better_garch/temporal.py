"""One-speed conditional variance filtering, with date-t return news and past option scores."""
import json
import math
from dataclasses import asdict,dataclass,replace
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import qmc

from .books import ROOT
from .engine import HestonNandi,Risk,array,pack
from .progress import Progress
from .study import SEED,Spec,advance,from_dict,history,physical_for,rescale


@dataclass(frozen=True)
class Dynamics:
    physical:HestonNandi
    risk:Risk
    error_sd:float=.24
    correlation:float=.55
    variance_news:float=0.
    return_news:float=0.
    marking_gain:float=0.

    @classmethod
    def read(cls, obj):
        return cls(HestonNandi(**obj["physical"]),Risk(**obj["risk"]),obj["error_sd"],
                   obj["correlation"],obj["variance_news"],obj["return_news"],obj.get("marking_gain",0.))


def parents(root=ROOT):
    frozen=json.loads((Path(root)/"frozen.json").read_text())
    base=HestonNandi(**frozen["physical"])
    out={}
    for name in ("HN","HT","Mixture"):
        sp=from_dict(frozen["models"][name]["spec"])
        out[name]=Dynamics(physical_for(base,sp),sp.risk,sp.error_sd,sp.error_corr)
    return out


def states(engine,market,cfg,paths=128,seed=SEED,end="2027",quiet=True):
    r,p=cfg.risk,cfg.physical
    if r.slow_noise or r.slow_persistence: raise ValueError("A single variance-premium speed is required")
    h=history(engine,market,p)
    measure_spec=Spec(1.,r,cfg.error_sd,cfg.correlation)
    fast=0.
    days=[d for d in market.days if d<end]
    pg=Progress("Filter one-speed state",len(days),not quiet,"sessions")
    for n,d in enumerate(days,1):
        idx=market.date_index[d]
        z=market.excess[idx-1]/math.sqrt(h[idx-1])-(p.equity_premium-.5)*math.sqrt(h[idx-1])
        fast+= cfg.variance_news*np.clip(np.log(h[idx]/h[idx-1]),-2.,2.) + cfg.return_news*np.clip(z,-4.,4.)
        if not np.isfinite(fast) or abs(fast+r.level)>7:raise FloatingPointError("Unstable variance risk state")
        a=pack(p,r,h[idx],fast,0.)
        pg.update(n,d)
        yield d,a
        score=0.
        book=market.measures[d]
        if cfg.marking_gain and book is not None:
            idx=book.measure
            k=array(book.k[idx])
            pred=engine._price(a,book.steps,k,paths,seed)
            sd=engine.implied_sd(k,pred)
            weight=np.exp(-((1-k)/.013)**2)
            score=2*float(np.average(book.log_iv[idx]-np.log(sd),weights=weight))
            fast=r.fast_persistence*fast+cfg.marking_gain*score
        else:
            if r.fast_noise and book is not None:
                score=advance(engine,a,r,measure_spec,book,paths,seed)
            fast=r.fast_persistence*fast+r.fast_noise*score


def temporal_loss(engine,market,cfg,year,*,paths=64,masked=False):
    err=0.;count=0
    end=f"{year+1}-01-01"
    start=f"{year}-01-01" if masked else "2022"
    try:
        for d,a in states(engine,market,cfg,paths=paths,end=end):
            if d<start:continue
            for c in market.daily[d]:
                obs=c.targets if masked else c.visible
                if not len(obs):continue
                pr=c.forward*c.discount*engine._price(a,c.steps,array(obs.strike/c.forward),paths,SEED)
                residual=pr-obs.mid
                err+=float(residual@residual);count+=len(residual)
        if count and math.isfinite(err):return math.sqrt(err/count)
    except (FloatingPointError,OverflowError):
        pass
    return 1e9


def fit_temporal(engine,market,quiet=False):
    base=parents()
    hn_list=[base["HN"],*[
        replace(base["HN"],physical=rescale(base["HN"].physical,s)) for s in (.60,.75,.9,1.1,1.25,1.55)]]
    def tune(name, configs, refine=False):
        configs=list(dict.fromkeys(configs))
        pg=Progress("2022-24 price calibration "+name,len(configs),not quiet,"candidates")
        rank=[]
        for i,c in enumerate(configs,1):
            loss=temporal_loss(engine,market,c,2024)
            rank.append((loss,i,c))
            pg.update(i,f"best RMSE {min(x[0] for x in rank):.3f}")
        rank.sort(key=lambda x:x[0])
        if refine:
            initial=rank[0][2]
            r=initial.risk
            x0=[r.level,r.fast_persistence,r.fast_noise]
            bounds=[(-1.25,1.5),(.12,.998),(.025,.6)]
            if name=="Mixture2":
                x0.extend([initial.variance_news,initial.return_news,r.stress_probability,r.stress_shift,r.stress_scale])
                bounds.extend([(-1.5,.65),(-.65,.3),(.018,.36),(.2,5.5),(.80,3.9)])
            budget=85 if name=="HT" else 145
            counter=Progress("Continuous fit "+name,budget,not quiet,"evaluations (budget)")
            tried=[]
            def obj(x):
                change=dict(level=x[0],fast_persistence=x[1],fast_noise=x[2])
                cfg=initial
                if name=="Mixture2":
                    change.update(stress_probability=x[5],stress_shift=x[6],stress_scale=x[7])
                    cfg=replace(cfg,variance_news=x[3],return_news=x[4])
                cfg=replace(cfg,risk=replace(r,**change))
                loss=temporal_loss(engine,market,cfg,2024)
                tried.append((loss,len(configs)+len(tried)+1,cfg))
                counter.update(len(tried))
                return loss
            minimize(obj,x0,bounds=bounds,method="Powell",options={"maxfev":budget,"ftol":.0007,"xtol":.015})
            counter.total=len(tried)
            counter.update(len(tried),f"completed within {budget} evaluations",force=True)
            # Keep a representative set of refined configurations plus distinct grid finalists.
            tried.sort(key=lambda x:x[0])
            shortlist=rank[:8]+tried[:1]+tried[1::max(1,len(tried)//6)][:5]
        else:shortlist=rank[:8]
        shortlist.append(next(t for t in rank if t[2]==configs[0]))
        candidates={cfg:(loss,i) for loss,i,cfg in shortlist}
        val=[]
        pg=Progress("2025 development strikes "+name,len(candidates),not quiet,"finalists")
        for j,(cfg,(loss,i)) in enumerate(candidates.items(),1):
            v=temporal_loss(engine,market,cfg,2025,paths=128,masked=True)
            val.append((v,loss,i,cfg));pg.update(j)
        val.sort(key=lambda x:x[:3])
        return val[0][3],{"n_grid":len(rank),"n_refine":len(tried) if refine else 0,
            "validation":[{"validation":v,"training":l,"id":i,"config":asdict(c)} for v,l,i,c in val]}
    hn,hn_log=tune("HN",hn_list)
    ht_coarse=[base["HT"]]
    for phi in (.55,.85,.965):
        for noise in (.08,.19,.32):
            for offset in (-.20,.16):
                r=replace(base["HT"].risk,level=base["HT"].risk.level+offset,fast_persistence=phi,fast_noise=noise)
                ht_coarse.append(replace(base["HT"],risk=r))
    ht,ht_log=tune("HT",ht_coarse,True)
    old=base["Mixture"]
    configs=[old]
    candidates=qmc.Sobol(8,scramble=True,seed=31579).random_base2(6)
    for v in candidates:
        r=replace(old.risk, level=-.35+1.05*v[0],fast_persistence=.38+.60*v[1],fast_noise=.07+.30*v[2],
                  stress_probability=.025+.21*v[3],stress_shift=1.+3.6*v[4],stress_scale=1.+1.8*v[5])
        configs.append(replace(old,risk=r,variance_news=-1.1+1.25*v[6],return_news=-.32+.38*v[7]))
    for bh in (-.85,-.45,0.):
        for bz in (-.24,-.12,0.):
            configs.append(replace(old,variance_news=bh,return_news=bz))
    new,new_log=tune("Mixture2",configs,True)
    trials=[new,old]
    for gain in (.35,.65,.95):
        for bh in (-.8,-.4,0.):
            for bz in (-.12,0.):
                trials.append(replace(old,marking_gain=gain,variance_news=bh,return_news=bz))
    for js in (2.2,3.,3.8,4.5):
        for jp in (.035,.065,.10):
            trials.append(replace(old,risk=replace(old.risk,stress_shift=js,stress_probability=jp)))
    trials=list(dict.fromkeys(trials))
    pg=Progress("One-speed tail and near-ATM updates",len(trials),not quiet,"finalists")
    second=[]
    for i,cfg in enumerate(trials,1):
        loss=temporal_loss(engine,market,cfg,2025,paths=128,masked=True)
        second.append((loss,i,cfg))
        pg.update(i)
    second.sort(key=lambda item:item[:2])
    new=second[0][2]
    new_log["near_atm_and_tail"]=[{"validation":v,"id":i,"config":asdict(c)} for v,i,c in second]
    return {"models":{k:asdict(v) for k,v in {"HN":hn,"HT":ht,"Mixture1":old,"Mixture2":new}.items()},
            "validation":{"HN":hn_log,"HT":ht_log,"Mixture2":new_log}}
