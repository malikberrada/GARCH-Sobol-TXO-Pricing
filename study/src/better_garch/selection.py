"""Freeze one-speed parameters and option-surface hyperparameters using pre-2026 data."""
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from .books import ROOT
from .engine import array
from .market import Market
from .progress import Progress
from .snapshot import CAL_PATHS, CURVE_PATHS, Smile, fit_candidates, recipes
from .study import SEED
from .temporal import Dynamics, fit_temporal, states

MODELS = ("HN","HT","Mixture1","Mixture2")
FAMILIES = ("level","shape","flexible")


def _alternatives(gram):
    """Build three fixed combinations from pooled squared errors on training masks."""
    n = len(gram)
    ranked = np.argsort(np.diag(gram),kind="stable")
    best = np.eye(1,n,int(ranked[0]))[0]
    top = ranked[:12]
    sub = gram[np.ix_(top,top)]
    scale = max(float(sub.diagonal().mean()),1.e-12)
    out = {"single":best}
    uniform = np.zeros(n)
    uniform[ranked[:4]] = .25
    out["top_four"] = uniform
    # Shrink the 12 weights toward equal weights to limit sensitivity to individual books.
    sub = sub/scale + .0005*np.eye(len(top))
    initial = np.full(len(top), 1/len(top))
    opt = minimize(lambda w: w@sub@w,initial,jac=lambda w:2*sub@w,
                   bounds=[(0.,1.)]*len(top),method="SLSQP",
                   constraints=[{"type":"eq","fun":lambda w:w.sum()-1,"jac":lambda w:np.ones_like(w)}],
                   options={"ftol":1.e-12,"maxiter":200})
    if opt.success:
        keep = np.where(opt.x>1.e-5,opt.x,0.)
        ensemble = np.zeros(n)
        ensemble[top] = keep/keep.sum()
        out["convex_combination"] = ensemble
    return out


def development(engine, markets, dynamics, quiet=False):
    candidates = recipes()
    model_names = (*MODELS,"Quotes")
    corrections, families, logs = {}, {}, {}
    for model in model_names:
        cfg = Dynamics.read(dynamics["HN" if model=="Quotes" else model])
        grams = np.zeros((2,2,len(candidates),len(candidates)))
        costs = np.zeros((2,2,len(FAMILIES)))
        counts = np.zeros((2,2),dtype=int)
        for fold,market in enumerate(markets):
            split = int(fold==2)
            start = "2025" if split else "2024"
            days = sum(start <= d < "2026" for d in market.days)
            pg = Progress(f"Closing-quote selection {model} mask {fold+1}/3",days,not quiet,"sessions")
            idx = 0
            for d,a in states(engine,market,cfg,paths=128,end="2026-01-01"):
                if d<start: continue
                for c in market.daily[d]:
                    if not len(c.targets): continue
                    mid = c.targets.mid
                    h = int(c.steps>1)
                    if model == "Quotes":
                        smile = Smile(engine,c,a,flat=True)
                    else:
                        fit = fit_candidates(engine,a,c)
                        smile = Smile(engine,c,fit["flexible"])
                        k = array(c.targets.strike/c.forward)
                        for j,key in enumerate(FAMILIES):
                            price = c.forward*c.discount*engine._price(fit[key],c.steps,k,CURVE_PATHS,SEED)
                            err = price-mid
                            costs[split,h,j] += err@err
                    errors = np.stack([smile.price(rule,c.targets.strike)-mid for rule in candidates])
                    grams[split,h] += errors@errors.T
                    counts[split,h] += len(mid)
                idx+=1
                pg.update(idx,d)
        corrections[model], families[model], logs[model] = {},{},{}
        for h,label in enumerate(("1","2-5")):
            train = grams[0,h]/counts[0,h]
            valid = grams[1,h]/counts[1,h]
            alternatives = _alternatives(train)
            scores = {k:float(np.sqrt(max(0.,w@valid@w))) for k,w in alternatives.items()}
            choice = min(scores,key=scores.get)
            w = alternatives[choice]
            corrections[model][label] = [{"recipe":candidates[i].record(),"weight":float(w[i])}
                                           for i in np.flatnonzero(w)]
            # The validation fold chooses the structural same-day calibration budget.
            families[model][label] = FAMILIES[int(costs[1,h].argmin())] if model!="Quotes" else None
            logs[model][label] = {"training_quotes":int(counts[0,h]),"validation_quotes":int(counts[1,h]),
                                 "single_train_rmse":np.sqrt(train.diagonal()).tolist(),
                                 "validation_ensemble_rmse":scores,"choice":choice,
                                 "validation_family_rmse":np.sqrt(costs[1,h]/counts[1,h]).tolist()
                                 if model!="Quotes" else []}
    return corrections, families, logs


def freeze(engine, root=ROOT, quiet=False, *, temporal=None):
    markets = [Market(engine,root,end="2026-01-01",fold=f,quiet=quiet) for f in (0,1,2)]
    fit = temporal if temporal is not None else fit_temporal(engine,markets[0],quiet)
    rules, families, scores = development(engine,markets,fit["models"],quiet)
    proto = {"development":"2022-01-01 through 2025-12-31",
             "test":["2026-01-01","2026-12-01"],"folds":[0,1,2],"seed":SEED,
             "state_paths":128,"fit_paths":CAL_PATHS,"surface_paths":CURVE_PATHS,"eval_paths":2048,
             "bootstrap":{"seed":13621,"daily_block":5,"repeats":3000}}
    hashes = json.loads((Path(root)/"book_sources.json").read_text())["sha256"]
    return {"version":"0.2.0","protocol":proto,"data_sha256":hashes,"models":fit["models"],
            "corrections":rules,"local_family":families,"candidates":[r.record() for r in recipes()],
            "validation":{"dynamics":fit["validation"],"corrections":scores}}


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
