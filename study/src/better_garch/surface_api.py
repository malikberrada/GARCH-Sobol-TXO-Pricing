"""Closing option prices and exact legacy-mode delegation."""
import json
from pathlib import Path

from .accuracy import ClosingSlice, _closing_state, closing_slice as previous_slice, frozen, price_at_close as previous_price
from .books import ROOT
from .density import DensitySlice,make_prior,strike_grid
from .guide import fit_guide,shape_bank
from .selection import fingerprint
from .snapshot import fit_candidates

PRECISION = {
    "reference":{"eval_paths":2048,"state_paths":128,"fit_paths":128,"surface_paths":512,"seed":1069},
    "high":{"eval_paths":8192,"state_paths":512,"fit_paths":512,"surface_paths":2048,"seed":7841}}
ALIASES={"Better":"Mixture2","Better_v2":"Mixture2","HN":"HN","HT":"HT","Mixture2":"Mixture2",
         "Better-v1":"Mixture1","Mixture1":"Mixture1","Quotes":"Quotes"}


def load_surface(path=None):
    obj=json.loads((Path(path) if path is not None else ROOT/"frozen_v3.json").read_text(encoding="utf8"))
    if obj["parent_sha256"]!=fingerprint(frozen()):
        raise ValueError("The one-speed dynamics differ from the registered release")
    return obj


def conditioned(engine,chain,params,config,name,numerics):
    grid=strike_grid(chain)
    seed=numerics["seed"]
    prior=make_prior(engine,params,chain,grid,numerics["surface_paths"],seed)
    bank=shape_bank(engine,chain,params,grid,prior,numerics["fit_paths"],seed)
    guide=fit_guide(engine,chain,grid,bank)
    surfaces={k:DensitySlice(engine,chain,grid,v) for k,v in (("native",prior),("adapted",guide))}
    from .regions import evaluate_slices
    curves=evaluate_slices(surfaces,config,name)
    return surfaces["native"],curves


def _parent(precision,chosen=None):
    if precision not in PRECISION:
        raise ValueError("Expected high or reference precision")
    p=frozen() if chosen is None else chosen
    return dict(p,protocol=dict(p["protocol"],**PRECISION[precision]))


def closing_slice(engine,day,series,*,model="Better",root=ROOT,chosen=None,quiet=True,
                  precision="high",common=False,config=None):
    if model not in ALIASES:raise ValueError("Unknown model")
    name=ALIASES[model]
    parent=_parent(precision,chosen)
    if name in ("Mixture1","Quotes"):
        return previous_slice(engine,day,series,model=name,root=root,chosen=parent,quiet=quiet)
    cfg=load_surface() if config is None else config
    first_month = min(cfg["monthly"])
    if day[:7] < first_month:
        raise ValueError(f"The first fitted monthly smile is {first_month}")
    _,chain,a=_closing_state(engine,day,series,name,root,parent,quiet)
    num=parent["protocol"]
    a=fit_candidates(engine,a,chain,paths=num["fit_paths"],seed=num["seed"])["flexible"]
    s,curves=conditioned(engine,chain,a,cfg,name,num)
    return ClosingSlice(s,curves["common" if common else name],day,series)


def price_at_close(engine,day,series,strikes,*,model="Better",mode="smile",root=ROOT,chosen=None,
                   side="put",quiet=True,precision="high",common=False,config=None):
    if model not in ALIASES or side not in ("put","call"):raise ValueError("Unknown model or side")
    if mode=="smile":
        s=closing_slice(engine,day,series,model=model,root=root,chosen=chosen,quiet=quiet,
                        precision=precision,common=common,config=config)
        return s.puts(strikes) if side=="put" else s.calls(strikes)
    actual="smile" if mode=="smile-v02" else mode
    return previous_price(engine,day,series,strikes,model=ALIASES[model],mode=actual,root=root,
                          chosen=_parent(precision,chosen),side=side,quiet=quiet)
