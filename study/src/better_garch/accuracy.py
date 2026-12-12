"""Walk-forward evaluation at permanent held-out strikes and closing slice API."""
import json
import math
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .acquire import write_csv
from .books import ROOT
from .engine import array
from .market import Market
from .progress import Progress
from .selection import MODELS, fingerprint
from .snapshot import Recipe, Smile, fit_candidates
from .temporal import Dynamics, states

LABELS = {"HN":"HN","HT":"HT","Mixture1":"Better_v1","Mixture2":"Better_v2"}
SIMPLE = Recipe("iv",0.,0.)
META = ("date","series","expiry","steps","strike","forward","discount","bid","ask","visible_otm","anchors","bracketed")


def frozen(root=ROOT):
    return json.loads((Path(root)/"frozen_v2.json").read_text(encoding="utf-8"))


def _pow2(n):
    if not isinstance(n,int) or n<2 or n & (n-1):
        raise ValueError("Path budgets must be integer powers of two >= 2")
    return n


@dataclass
class ClosingSlice:
    """One arbitrage-controlled terminal marginal in TAIEX index points."""
    smile: Smile
    curve: np.ndarray
    day: str
    series: str

    def puts(self, strikes):
        return self.smile.price_curve(self.curve,strikes)

    def calls(self, strikes):
        k = array(np.atleast_1d(strikes))/self.smile.forward
        return np.maximum(0., self.puts(strikes) + self.smile.fd*(1.-k))


def _closing_state(engine, day, series, model, root, chosen, quiet):
    if model not in (*MODELS,"Quotes"):
        raise ValueError("Expected HN, HT, Mixture1, Mixture2 or Quotes")
    stop = (date.fromisoformat(day)+timedelta(days=1)).isoformat()
    ref = frozen(root) if chosen is None else chosen
    proto = ref["protocol"]
    market = Market(engine,root,end=stop,quiet=quiet)
    choices = {c.series:c for c in market.daily.get(day,())}
    if series not in choices:
        raise ValueError(f"Series unavailable on {day}. Available series: {', '.join(choices)}")
    c = choices[series]
    cfg = Dynamics.read(ref["models"]["HN" if model=="Quotes" else model])
    a = next(a for d,a in states(engine,market,cfg,paths=proto["state_paths"],seed=proto["seed"],
                                  end=stop,quiet=quiet) if d==day)
    return ref, c, a


def closing_slice(engine, day, series, *, model="Mixture2", root=ROOT, chosen=None, quiet=True):
    """Return a fitted closing slice. Permanently reserved strikes never enter its fit."""
    ref,c,a = _closing_state(engine,day,series,model,root,chosen,quiet)
    proto = ref["protocol"]
    if model!="Quotes":
        a = fit_candidates(engine,a,c,paths=proto["fit_paths"],seed=proto["seed"])["flexible"]
    sm = Smile(engine,c,a,paths=proto["surface_paths"],seed=proto["seed"],flat=model=="Quotes")
    curve = sm.combined_curve(ref["corrections"][model]["1" if c.steps==1 else "2-5"])
    return ClosingSlice(sm,curve,day,series)


def price_at_close(engine, day, series, strikes, *, model="Mixture2", mode="smile",
                   root=ROOT, chosen=None, side="put", quiet=True):
    """Historical, locally calibrated or smile-corrected European prices at one close."""
    if side not in ("put","call") or mode not in ("prior","local","smile"):
        raise ValueError("Invalid option side or pricing mode")
    if mode=="smile":
        section = closing_slice(engine,day,series,model=model,root=root,chosen=chosen,quiet=quiet)
        return section.puts(strikes) if side=="put" else section.calls(strikes)
    if model=="Quotes":
        raise ValueError("The pure quote benchmark requires mode=smile")
    ref,c,a = _closing_state(engine,day,series,model,root,chosen,quiet)
    proto = ref["protocol"]
    if mode=="local":
        family = ref["local_family"][model]["1" if c.steps==1 else "2-5"]
        a = fit_candidates(engine,a,c,paths=proto["fit_paths"],seed=proto["seed"])[family]
    k = array(np.atleast_1d(strikes))/c.forward
    if k.ndim!=1 or not len(k) or not np.isfinite(k).all() or np.any(k<=0):
        raise ValueError("Expected a vector of finite positive strikes")
    p = engine._price(a,c.steps,k,proto["eval_paths"],proto["seed"])
    p = np.maximum(p,np.maximum(0.,k-1.))
    return c.forward*c.discount*(p if side=="put" else np.maximum(0.,p+1.-k))


def evaluate(engine, market, chosen, quiet=False, *, seed=None, paths=None,
             state_paths=None, fit_paths=None, surface_paths=None):
    proto = chosen["protocol"]
    budgets = {k:_pow2(v if v is not None else proto[k]) for k,v in {
        "eval_paths":paths,"state_paths":state_paths,"fit_paths":fit_paths,"surface_paths":surface_paths}.items()}
    seed = proto["seed"] if seed is None else seed
    start,end = proto["test"]
    test_dates = [d for d in market.days if start<=d<end]
    by_model = {}
    pg = Progress("Filter index returns and visible past options",len(MODELS),not quiet,"models")
    for i,(model,obj) in enumerate(((m,chosen["models"][m]) for m in MODELS),1):
        by_model[model] = {d:a for d,a in states(engine,market,Dynamics.read(obj),
            paths=budgets["state_paths"],seed=seed,end=end) if d>=start}
        pg.update(i,LABELS[model])
    rows=[]
    pg=Progress("Price permanent holdouts in chronological order",len(test_dates),not quiet,"sessions")
    for i,d in enumerate(test_dates,1):
        for c in market.daily[d]:
            target = c.targets
            if not len(target): continue
            k = array(target.strike/c.forward)
            fd = c.forward*c.discount
            horizon = "1" if c.steps==1 else "2-5"
            columns={}
            for model in MODELS:
                tag = LABELS[model]
                params = by_model[model][d]
                columns[tag+"_prior"] = fd*engine._price(params,c.steps,k,budgets["eval_paths"],seed)
                fit = fit_candidates(engine,params,c,paths=budgets["fit_paths"],seed=seed)
                selected = fit[chosen["local_family"][model][horizon]]
                columns[tag+"_local"] = fd*engine._price(selected,c.steps,k,budgets["eval_paths"],seed)
                sm = Smile(engine,c,fit["flexible"],paths=budgets["surface_paths"],seed=seed)
                curve = sm.combined_curve(chosen["corrections"][model][horizon])
                columns[tag+"_smile"] = sm.price_curve(curve,target.strike)
            qsm = Smile(engine,c,params,flat=True)
            columns["Quotes_linear"] = qsm.price(SIMPLE,target.strike)
            qcurve = qsm.combined_curve(chosen["corrections"]["Quotes"][horizon])
            columns["Quotes_tuned"] = qsm.price_curve(qcurve,target.strike)
            anchor = c.anchors.strike
            for j,strike in enumerate(target.strike):
                bracketed = bool(len(anchor) and anchor[0]<strike<anchor[-1])
                rows.append((d,c.series,c.expiry,c.steps,int(strike),c.forward,c.discount,
                             target.bid[j],target.ask[j],len(c.visible),len(anchor),int(bracketed),
                             *(v[j] for v in columns.values())))
        pg.update(i,f"{d} | {len(rows)} quotes")
    if not rows:
        raise ValueError("No eligible held-out put in the test period")
    return rows,list(columns),dict(budgets,seed=seed)


def _intervals(dates,errors,models,config,quiet):
    days,day = np.unique(dates,return_inverse=True)
    n = len(days)
    summed = np.zeros((n,len(models)))
    np.add.at(summed,day,errors**2)
    counts = np.bincount(day)
    comparisons = {}
    for mode in ("prior","local","smile"):
        target = "Better_v2_"+mode
        controls = [m+"_"+mode for m in ("HN","HT","Better_v1")]
        if mode=="smile": controls.extend(["Quotes_linear","Quotes_tuned"])
        comparisons[target] = controls
    size,b,reps = n,config["daily_block"],config["repeats"]
    rng = np.random.default_rng(config["seed"])
    pg=Progress("Paired moving-block confidence intervals",reps,not quiet,"resamples")
    samples=[]
    for start in range(0,reps,100):
        picks = rng.integers(0,size,size=(min(100,reps-start),math.ceil(n/b)))
        ix = ((picks[:,:,None]+np.arange(b))%n).reshape(len(picks),-1)[:,:n]
        rmse = np.sqrt(summed[ix].sum(axis=1)/counts[ix].sum(axis=1)[:,None])
        samples.append(rmse)
        pg.update(start+len(picks))
    samples = np.vstack(samples)
    bounds = {}
    for target,controls in comparisons.items():
        t = models.index(target)
        bounds[target] = {}
        for c in controls:
            ci = models.index(c)
            pct = 100*(1-samples[:,t]/samples[:,ci])
            diff = samples[:,ci]-samples[:,t]
            bounds[target][c] = {"gain_pct_CI95":np.quantile(pct,[.025,.975]).tolist(),
                                  "rmse_point_reduction_CI95":np.quantile(diff,[.025,.975]).tolist()}
    return bounds


def report(rows,models,params,chosen,out,backend,quiet=False):
    out = Path(out)
    out.mkdir(parents=True,exist_ok=True)
    dates=np.array([r[0] for r in rows]); month=np.array([int(d[5:7]) for d in dates])
    data=np.array([r[3:] for r in rows],dtype=float)
    steps,k,forward,disc,bid,ask,visible,anchors,bracketed=data[:,:9].T
    prices=data[:,9:]
    if prices.shape!=(len(dates),len(models)) or not np.isfinite(prices).all():
        raise FloatingPointError("Nonfinite or missing price on the common evaluation grid")
    err=prices-((bid+ask)/2)[:,None]
    mon=k/forward
    masks={"All":np.ones(len(err),dtype=bool),"2026Q1":month<=3,"2026Q2":(month>=4)&(month<=6),
           "2026Q3":(month>=7)&(month<=9),"2026OctNov":month>=10,"1_session":steps==1,"2_to_5_sessions":steps>1,
           "K/F_0.93_0.96":mon<.96,"K/F_0.96_0.98":(mon>=.96)&(mon<.98),"K/F_0.98_1.00":mon>=.98,
           "bracketed":bracketed==1,"outside_anchor_range":bracketed==0}
    segments={}
    for key,mask in masks.items():
        if not mask.any(): continue
        e=err[mask];p=prices[mask]
        metrics = {}
        for label,v in {
            "rmse":np.sqrt(np.mean(e**2,axis=0)), "mae":np.abs(e).mean(axis=0), "bias":e.mean(axis=0),
            "median_abs":np.median(abs(e),axis=0),
            "inside_pct":100*((p>=bid[mask,None])&(p<=ask[mask,None])).mean(axis=0)}.items():
            metrics[label] = dict(zip(models,map(float,v)))
        segments[key]={"n":int(mask.sum()),"sessions":len(set(dates[mask])),"unique_strikes":len(set(k[mask])),
                       "median_spread":float(np.median(ask[mask]-bid[mask])),"metrics":metrics}
    ci=_intervals(dates,err,models,chosen["protocol"]["bootstrap"],quiet)
    write_csv(out/"predictions.csv.gz",[*META,*models],rows)
    return {"version":chosen["version"],"backend":backend,"parameters_sha256":fingerprint(chosen),"numerics":params,
            "unit":"TAIEX index points","first":min(dates),"last":max(dates),
            "segments":segments,"paired_bootstrap":ci}
