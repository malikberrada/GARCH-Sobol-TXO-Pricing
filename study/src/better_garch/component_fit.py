"""Select two persistence rates on authorized TXO strikes through 2025."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from itertools import product
import multiprocessing

import numpy as np
from threadpoolctl import threadpool_limits

from .accuracy import frozen
from .books import ROOT
from .components import VarianceComponents, component_states, parent_dynamics
from .engine import Engine,array
from .market import Market
from .progress import Progress
from .selection import fingerprint
from .snapshot import fit_candidates
from .surface_api import conditioned, load_surface
from .temporal import states


def candidates():
    return [VarianceComponents(f,s,w,l)
            for f,s,w,l in product((.84,.88,.91,.932,.95),(.974,.987,.995),(.18,.35,.55),(-.12,0.,.12))]


def _state_path(engine,market,p,spec,num):
    arg=(num["state_paths"],num["seed"])
    return states(engine,market,p,*arg) if spec is None else component_states(engine,market,spec,*arg,dynamics=p)


def _loss(engine,market,spec,stage,surface):
    p=parent_dynamics()
    if stage=="training":
        first,last="2023","2025"
        num={"state_paths":64,"eval_paths":256,"seed":7841}
    else:
        first,last="2025","2026"
        num={"state_paths":256,"fit_paths":256,"eval_paths":2048,"surface_paths":1024,"seed":7841}
    metric_count=1 if stage=="training" else 4
    ss=np.zeros((2,metric_count));counts=np.zeros(2,dtype=int)
    show=(stage=="validation" and not _quiet)
    bar=Progress("Development mask",sum(first<=d<last for d in market.days),show,"sessions")
    done=0
    for d,a in _state_path(engine,market,p,spec,num):
        if not first<=d<last:continue
        for c in market.daily[d]:
            if not len(c.targets):continue
            obs=c.targets
            k=array(obs.strike/c.forward)
            fd=c.forward*c.discount
            pred=[fd*engine._price(a,c.steps,k,num["eval_paths"],num["seed"])]
            if stage!="training":
                local=fit_candidates(engine,a,c,paths=num["fit_paths"],seed=num["seed"])["flexible"]
                pred.append(fd*engine._price(local,c.steps,k,num["eval_paths"],num["seed"]))
                surf,curves=conditioned(engine,c,local,surface,"Mixture2",num)
                pred.extend(surf.points(curves[key],obs.strike) for key in ("common","Mixture2"))
            ix=int(c.steps>1)
            err=np.asarray(pred)-obs.mid
            ss[ix]+=np.sum(err*err,axis=1);counts[ix]+=len(obs)
        done+=1
        bar.update(done,d)
    if not counts.all():raise ValueError("Each maturity bucket needs development quotes")
    return ss,counts


def _worker_init(backend,root,stage,quiet):
    global _engine,_markets,_stage,_surface,_threads,_quiet
    _quiet=quiet
    _threads=threadpool_limits(limits=1,user_api="blas")
    _engine=Engine(backend)
    _stage=stage
    masks=(0,) if stage=="training" else (1,2)
    end="2025-01-01" if stage=="training" else "2026-01-01"
    _markets=[Market(_engine,root,end=end,fold=fold,quiet=True) for fold in masks]
    _surface=load_surface()
    _surface["monthly"]={"2026-01":_surface["monthly"]["2026-01"]}


def _worker(spec):
    if multiprocessing.current_process().name!="MainProcess":
        os.environ["BETTER_GARCH_PROGRESS_LABEL"]=multiprocessing.current_process().name
    ss,counts=zip(*[_loss(_engine,m,spec,_stage,_surface) for m in _markets])
    s=np.sum(ss,axis=0);n=np.sum(counts,axis=0)
    return {"parameters":spec.record() if spec else None,"counts":n.tolist(),
            "rmse":np.sqrt(s/n[:,None]).tolist(),"pooled_rmse":np.sqrt(s.sum(axis=0)/n.sum()).tolist()}


def _stage_run(root,stage,entries,workers,backend,quiet):
    pg=Progress(("2023-24 component search" if stage=="training" else "2025 held-out strike selection"),
                len(entries),not quiet,"specifications")
    out=[None]*len(entries)
    if workers==1:
        _worker_init(backend,root,stage,quiet)
        try:
            for i,s in enumerate(entries):
                out[i]=_worker(s);pg.update(i+1)
        finally:
            _engine.close()
            _threads.restore_original_limits()
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_worker_init,initargs=(backend,root,stage,quiet)) as pool:
            futures={pool.submit(_worker,s):i for i,s in enumerate(entries)}
            for j,r in enumerate(as_completed(futures),1):
                out[futures[r]]=r.result();pg.update(j)
    return out


def fit_components(root=ROOT,backend="cpu",workers=1,quiet=False):
    if workers<1:raise ValueError("workers must be positive")
    grid=candidates()
    training=_stage_run(root,"training",[None,*grid],workers,backend,quiet)
    base=np.asarray(training[0]["rmse"])
    for row in training:
        rel=np.asarray(row["rmse"])/base
        row["loss"]=float(.65*np.mean(rel)+.35*max(rel[:,0]))
    ranked=sorted(training[1:],key=lambda v:v["loss"])
    shortlist=[]
    def add(row):
        s=VarianceComponents(**row["parameters"])
        if s not in shortlist:shortlist.append(s)
    for row in ranked[:3]:add(row)
    for w in (.18,.35,.55):
        add(next(v for v in ranked if v["parameters"]["slow_weight"]==w))
    for s in (.974,.987,.995):
        add(next(v for v in ranked if v["parameters"]["slow_persistence"]==s))
    # Include near-parent short-horizon sensitivities for each slow-factor weight.
    ph=parent_dynamics().physical
    original=ph.beta+ph.alpha*ph.gamma**2
    for w in (.18,.35,.55):
        select=[r for r in ranked if r["parameters"]["slow_weight"]==w and r["parameters"]["risk_level_offset"]==0]
        def distance(r):
            a=r["parameters"]
            return abs((1-w)*a["fast_persistence"]+w*a["slow_persistence"]-original)
        add(min(select,key=distance))
    rows=_stage_run(root,"validation",[None,*shortlist],workers,backend,quiet)
    ref=np.asarray(rows[0]["rmse"])
    pool_ref=np.asarray(rows[0]["pooled_rmse"])
    for r in rows:
        cell=np.asarray(r["rmse"])/ref
        aggregate=np.asarray(r["pooled_rmse"])/pool_ref
        # The three pricing modes carry equal weight; the smile policies share theirs.
        weights=np.array([1/3,1/3,1/6,1/6])
        r["selection_loss"]=float(.40*(aggregate@weights)+.25*(cell.mean(axis=0)@weights)
                                  +.35*np.max(np.maximum(cell,1.)))
    winner=min(rows[1:],key=lambda x:x["selection_loss"])
    return {"version":"0.4.0","parent_parameters_sha256":fingerprint(frozen()),
            "parent_smile_sha256":fingerprint(load_surface()),"chosen":winner["parameters"],
            "train_before":"2025-01-01","validation_before":"2026-01-01",
            "training_mask":[0],"validation_masks":[1,2],
            "columns":["prior","local","common","smile"],"buckets":["1","2-5"],
            "training":training,"validation":rows}

def train(engine,root=ROOT,workers=1,quiet=False):
    from .level_anchor import fit_anchor
    from .mark_fit import fit_marks
    cfg=fit_components(root,"cuda" if engine.gpu else "cpu",workers,quiet)
    cfg["anchor"]=fit_anchor(engine,root,cfg,quiet)
    cfg["marks"]=fit_marks(engine,root,cfg,quiet)
    return cfg
