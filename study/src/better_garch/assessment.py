"""Paired evaluation on prior regular sessions, new regular sessions, and after-hours sessions."""
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from .accuracy import frozen
from .acquire import write_csv
from .books import ROOT
from .cli import save
from .engine import array
from .market import Market
from .night import night_chains
from .packets import NAMES
from .progress import Progress
from .selection import fingerprint
from .snapshot import Smile,fit_candidates
from .study import Spec,advance
from .surface_api import PRECISION,conditioned
from .temporal import Dynamics,states

LABEL={"HN":"HN","HT":"HT","Mixture2":"Better"}
STAGES=("prior","local","smile_v02","common","smile")
COLS=[n+"_"+mode for n in ("HN","HT","Better") for mode in STAGES]+["Quotes_v02"]
META=("date","series","expiry","steps","strike","forward","discount","bid","ask","anchors","wide_anchors")


def _night_state(engine,cfg,at_prev,observations,num):
    # Only yesterday's regular return/state and yesterday's observed option score enter here.
    # The next regular close and all night-time hidden strikes are inaccessible.
    state=at_prev.copy()
    r=cfg.risk
    if r.fast_noise:
        if cfg.marking_gain or cfg.variance_news or cfg.return_news:
            raise ValueError("This overnight filter requires the registered one-speed score specification")
        spec=Spec(1.,r,cfg.error_sd,cfg.correlation)
        gain=advance(engine,state,r,spec,observations,num["state_paths"],num["seed"]) if observations is not None else 0.
        state[7]=r.fast_persistence*state[7]+r.fast_noise*gain
    return state


def predict(engine,c,a,chosen,cfg,num,n):
    obs=c.targets
    k=array(obs.strike/c.forward)
    fd=c.discount*c.forward
    p=fd*engine._price(a,c.steps,k,num["eval_paths"],num["seed"])
    fit=fit_candidates(engine,a,c,paths=num["fit_paths"],seed=num["seed"])
    h="1" if c.steps==1 else "2-5"
    a_local=fit[chosen["local_family"][n][h]]
    local=fd*engine._price(a_local,c.steps,k,num["eval_paths"],num["seed"])
    old=Smile(engine,c,fit["flexible"],paths=num["surface_paths"],seed=num["seed"])
    prev=old.price_curve(old.combined_curve(chosen["corrections"][n][h]),obs.strike)
    surf,curves=conditioned(engine,c,fit["flexible"],cfg,n,num)
    return np.vstack([p,local,prev,surf.points(curves["common"],obs.strike),surf.points(curves[n],obs.strike)])


def _resamples(dates,errors,config,quiet):
    labels={n:j for j,n in enumerate(COLS)}
    days,ix=np.unique(dates,return_inverse=True)
    n=len(days);counts=np.bincount(ix)
    ss=np.zeros((n,len(COLS)))
    np.add.at(ss,ix,errors**2)
    draws=[]
    block=config["short_sample_block"] if n<20 else config["block"]
    rng=np.random.default_rng(config["seed"])
    B=config["repeats"]
    pg=Progress("Paired confidence intervals",B,not quiet,"resamples")
    for i in range(0,B,100):
        off=rng.integers(0,n,size=(min(100,B-i),math.ceil(n/block)))
        sample=((off[:,:,None]+np.arange(block))%n).reshape(len(off),-1)[:,:n]
        draws.append(np.sqrt(ss[sample].sum(axis=1)/counts[sample].sum(axis=1)[:,None]))
        pg.update(i+len(off))
    draws=np.concatenate(draws)
    result={}
    for stage in ("prior","local","common","smile"):
        name="Better_"+stage
        opponents=["HN_"+stage,"HT_"+stage]
        if stage=="smile":opponents+=["Better_smile_v02","HN_smile_v02","HT_smile_v02","Quotes_v02"]
        for baseline in opponents:
            a,b=labels[name],labels[baseline]
            gain=100*(1-draws[:,a]/draws[:,b])
            delta=draws[:,b]-draws[:,a]
            result[name+"_vs_"+baseline]={"gain_pct_CI95":np.quantile(gain,[.025,.975]).tolist(),
                                          "points_CI95":np.quantile(delta,[.025,.975]).tolist(),
                                          "days_lower_SSE":int((ss[:,a]<ss[:,b]).sum()),"block":block}
    return result


def summarize(rows,cfg,quiet=False):
    if not rows:raise ValueError("No eligible held-out quotes in this sample")
    dates=np.array([r[0] for r in rows]);months=np.array([int(d[5:7]) for d in dates])
    vals=np.asarray([r[3:] for r in rows],dtype=float)
    steps,k,f,df,bid,ask,anchor,wide=vals[:,:8].T
    preds=vals[:,8:];err=preds-(bid+ask)[:,None]*.5
    if not np.isfinite(preds).all():raise ValueError("Unpaired or nonfinite prices")
    masks={"All":np.ones(len(rows),bool),"1 session":steps==1,"2-5 sessions":steps>1}
    for q in range(4):masks[f"Q{q+1}"]=(months-1)//3==q
    data={}
    for label,mask in masks.items():
        if not mask.any():continue
        e=err[mask];prices=preds[mask]
        metrics={"rmse":np.sqrt(np.mean(e*e,axis=0)),"mae":np.mean(abs(e),axis=0),
                 "bias":np.mean(e,axis=0),"inside_pct":100*np.mean((prices>=bid[mask,None])&(prices<=ask[mask,None]),axis=0)}
        data[label]={"quotes":int(mask.sum()),"dates":int(len(set(dates[mask]))),"strikes":int(len(set(k[mask]))),
                     **{n:dict(zip(COLS,map(float,v))) for n,v in metrics.items()}}
    return {"first":min(dates),"last":max(dates),"books":len(set((r[0],r[1]) for r in rows)),
            "segments":data,"paired":_resamples(dates,err,cfg["bootstrap"],quiet)}


def run(engine,config,out,root=ROOT,precision="high",which="all",quiet=False):
    root,out=Path(root),Path(out);out.mkdir(exist_ok=True,parents=True)
    num=PRECISION[precision]
    parent=frozen()
    if fingerprint(parent)!=config["parent_sha256"]:raise ValueError("Parent dynamics hash mismatch")
    use=list(config["samples"]) if which=="all" else [which]
    market=Market(engine,root,end="2026-12-11" if "new_regular" in use else "2026-12-01",quiet=quiet)
    hist={};dyn={}
    pg=Progress("Causal histories",len(NAMES),not quiet,"models")
    for i,n in enumerate(NAMES,1):
        dyn[n]=Dynamics.read(parent["models"][n])
        hist[n]={d:a for d,a in states(engine,market,dyn[n],num["state_paths"],num["seed"]) if d>="2025-12"}
        pg.update(i,n)
    output={"version":"0.3.0","precision":precision,"numerics":num,"backend":engine.name,
            "frozen_sha256":fingerprint(config),"unit":"TAIEX index points","cohorts":{}}
    for sample in use:
        start,end=config["samples"][sample]
        overnight=sample=="new_after_hours"
        if overnight:
            books=[(prev,c) for prev,c in night_chains(engine,market,root) if start<=c.day<end]
        else:
            books=[(d,c) for d in market.days if start<=d<end for c in market.daily[d] if len(c.targets)]
        rows=[]
        pg=Progress(sample+" three models, same visible strikes",len(books),not quiet,"books")
        for i,(d,c) in enumerate(books,1):
            mat=[]
            for n in NAMES:
                a=hist[n][d]
                if overnight:a=_night_state(engine,dyn[n],a,market.measures[d],num)
                mat.extend(predict(engine,c,a,parent,config,num,n))
            old=Smile(engine,c,a,flat=True)
            h="1" if c.steps==1 else "2-5"
            mat.append(old.price_curve(old.combined_curve(parent["corrections"]["Quotes"][h]),c.targets.strike))
            for j,p in enumerate(np.asarray(mat).T):
                meta=[c.day,c.series,c.expiry,c.steps,int(c.targets.strike[j]),c.forward,c.discount,
                      c.targets.bid[j],c.targets.ask[j],len(c.anchors),len(c.wide)]
                rows.append([*meta,*p])
            pg.update(i,c.day)
        result=summarize(rows,config,quiet)
        write_csv(out/(sample+".csv.gz"),[*META,*COLS],rows)
        save(out/(sample+".json"),result)
        totals=result["segments"]["All"]
        print(sample,totals["quotes"],"RMSE"," | ".join(f"{n} {totals['rmse'][n+'_smile']:.5f}" for n in ("HN","HT","Better")),flush=True)
        output["cohorts"][sample]=result
    save(out/"summary.json",output)
    return output
