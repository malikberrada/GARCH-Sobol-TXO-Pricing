"""Two-speed option prices with a shared historical level and matched smile policies."""
from datetime import date,timedelta
import json
from pathlib import Path

import numpy as np

from .accuracy import ClosingSlice,frozen
from .books import ROOT
from .components import VarianceComponents,after_close,component_states
from .engine import array
from .level_anchor import anchor_vector
from .market import Market
from .refine import closing_adjustment,moved
from .selection import fingerprint
from .snapshot import fit_candidates
from .surface_api import PRECISION,conditioned,load_surface
from .temporal import Dynamics,states
from . import surface_api as previous

MODELS=("HN","HT","OneSpeed","TwoSpeed","Collapsed")
MODES=("prior","local","common","smile")
ALIASES={**previous.ALIASES,"Better":"TwoSpeed","TwoSpeed":"TwoSpeed","OneSpeed":"OneSpeed","Collapsed":"Collapsed"}


def load_components(path=None):
    value=json.loads((Path(path) if path is not None else ROOT/"frozen_v4.json").read_text(encoding="utf8"))
    if value["parent_parameters_sha256"]!=fingerprint(frozen()) or value["parent_smile_sha256"]!=fingerprint(load_surface()):
        raise ValueError("Incompatible parent parameters or smile weights")
    return value


def _family(name):
    return name if name in ("HN","HT") else "Mixture2"


def state_stream(engine,market,name,spec,num,parent,end="2027",quiet=True):
    dyn=Dynamics.read(parent["models"][_family(name)])
    if name=="TwoSpeed":
        return component_states(engine,market,spec,num["state_paths"],num["seed"],end=end,quiet=quiet,dynamics=dyn)
    if name=="Collapsed":raise ValueError("The matched collapse uses the initial two-component state")
    return states(engine,market,dyn,num["state_paths"],num["seed"],end=end,quiet=quiet)


def parameters_at(engine,market,hist,day,asof,name,num,parent):
    a=hist[asof]
    if asof==day:return a
    dyn=Dynamics.read(parent["models"][_family(name)])
    result=a.copy()
    result[7]=after_close(engine,a,dyn,market.measures[asof],num["state_paths"],num["seed"])
    return result


def collapse(a):
    """Match the initial variance and aggregate loading of a single shock at equal levels."""
    out=a[:16].copy()
    scale=(1-a[20])*a[18]+a[20]*a[19]
    out[0]*=scale
    out[1]=1.-scale*(1.-out[1])
    out[2]*=scale
    return out


def initial_states(free,name,config):
    if name in ("HN","HT","OneSpeed"):
        return free[name],free[name]
    a=free["TwoSpeed"]
    prior=anchor_vector(a,free["OneSpeed"],*config["anchor"]["chosen"])
    if name=="Collapsed":return collapse(prior),collapse(a)
    return prior,a


def local_params(engine,a,c,name,num,parent):
    fits=fit_candidates(engine,a,c,paths=num["fit_paths"],seed=num["seed"])
    tag="1" if c.steps==1 else "2-5"
    return fits[parent["local_family"][_family(name)][tag]],fits["flexible"]


def calibrated(engine,a,c,name,num,parent,config):
    base,flex=local_params(engine,a,c,name,num,parent)
    strength=config["marks"]["1" if c.steps==1 else "2-5"]
    delta=closing_adjustment(engine,base,c,num) if strength["local"] or strength["smile"] else np.zeros(3)
    local=moved(base,strength["local"]*delta)
    if strength["smile"]:
        if not np.array_equal(base,flex):delta=closing_adjustment(engine,flex,c,num)
        flex=moved(flex,strength["smile"]*delta)
    return base,local,flex


def raw_price(engine,c,a,num,k):
    prices=engine._price(a,c.steps,k,num["eval_paths"],num["seed"])
    return c.forward*c.discount*np.maximum(prices,np.maximum(k-1.,0.))


def mark_all(engine,c,free,name,num,parent,surface,config,strikes):
    k=array(strikes/c.forward)
    prior,a=initial_states(free,name,config)
    base,local,flex=calibrated(engine,a,c,name,num,parent,config)
    v,curves=conditioned(engine,c,flex,surface,_family(name),num)
    result=[raw_price(engine,c,prior,num,k),raw_price(engine,c,local,num,k),
            v.points(curves["common"],strikes),v.points(curves[_family(name)],strikes)]
    if name=="OneSpeed":
        original,old_curves=conditioned(engine,c,base,surface,"Mixture2",num)
        result.extend([result[0],raw_price(engine,c,base,num,k),
                       original.points(old_curves["common"],strikes),
                       original.points(old_curves["Mixture2"],strikes)])
    if name=="TwoSpeed":
        result.extend([raw_price(engine,c,a,num,k),raw_price(engine,c,base,num,k)])
    return np.asarray(result)


def _context(engine,day,series,name,root,precision,components,chosen,quiet):
    if day<"2026-01-01":raise ValueError("The first fitted monthly smile is 2026-01")
    if precision not in PRECISION:raise ValueError("Select high or reference precision")
    stop=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    market=Market(engine,root,end=stop,quiet=quiet)
    control=load_components() if components is None else components
    spec=VarianceComponents(**control["chosen"])
    num=PRECISION[precision];parent=chosen or frozen()
    lookup={c.series:c for c in market.daily.get(day,())}
    if series not in lookup and day in market.date_index:
        from .short_panel import panels
        more=panels(engine,market,root,["regular_6_10"],include_empty=True)
        lookup.update({c.series:c for _,c in more["regular_6_10"] if c.day==day})
    if series not in lookup:raise ValueError(f"No eligible regular {series} book on {day}. Available series: {', '.join(lookup)}")
    names=("TwoSpeed","OneSpeed") if name in ("TwoSpeed","Collapsed") else (name,)
    free={n:next(a for d,a in state_stream(engine,market,n,spec,num,parent,stop,quiet) if d==day) for n in names}
    prior,local=initial_states(free,name,control)
    return control,num,parent,lookup[series],prior,local


def closing_slice(engine,day,series,*,model="Better",root=ROOT,chosen=None,quiet=True,
                  precision="high",common=False,config=None,components=None):
    if model not in ALIASES:raise ValueError("Unknown model")
    name=ALIASES[model]
    if name not in MODELS:
        return previous.closing_slice(engine,day,series,model=name,root=root,chosen=chosen,quiet=quiet,
                                      precision=precision,common=common,config=config)
    control,num,parent,c,_,a=_context(engine,day,series,name,root,precision,components,chosen,quiet)
    _,_,flex=calibrated(engine,a,c,name,num,parent,control)
    surf,curves=conditioned(engine,c,flex,config or load_surface(),_family(name),num)
    return ClosingSlice(surf,curves["common" if common else _family(name)],day,series)


def price_at_close(engine,day,series,strikes,*,model="Better",mode="smile",root=ROOT,chosen=None,
                   side="put",quiet=True,precision="high",common=False,config=None,components=None):
    if model not in ALIASES or side not in ("put","call"):raise ValueError("Unknown model or option side")
    name=ALIASES[model]
    if mode=="smile":
        slice_=closing_slice(engine,day,series,model=model,root=root,chosen=chosen,quiet=quiet,
                             precision=precision,common=common,config=config,components=components)
        return slice_.puts(strikes) if side=="put" else slice_.calls(strikes)
    if name not in MODELS or mode=="smile-v02":
        return previous.price_at_close(engine,day,series,strikes,model=_family(name) if name in MODELS else name,
                       mode=mode,root=root,chosen=chosen,side=side,quiet=quiet,precision=precision,config=config)
    if mode not in ("prior","local","raw-prior","raw-local"):raise ValueError("Invalid price mode")
    control,num,parent,c,a,free=_context(engine,day,series,name,root,precision,components,chosen,quiet)
    if mode=="raw-prior":a=free
    if mode in ("local","raw-local"):
        base,local,_=calibrated(engine,free,c,name,num,parent,control)
        a=local if mode=="local" else base
    k=array(np.atleast_1d(strikes))/c.forward
    if k.ndim!=1 or not k.size or not np.isfinite(k).all() or np.any(k<=0):raise ValueError("Invalid strikes")
    put=raw_price(engine,c,a,num,k)
    return put if side=="put" else np.maximum(0.,put+c.forward*c.discount*(1.-k))
