"""Native first-moment checks and independence of the marked surface from held-out labels."""
from copy import deepcopy

import numpy as np

from .accuracy import frozen
from .engine import array
from .market import Market,Observations
from .snapshot import fit_candidates
from .surface_api import PRECISION,conditioned,load_surface
from .temporal import Dynamics,states


def checks(engine):
    cfg=load_surface();parent=frozen()
    market=Market(engine,end="2025-04-01",fold=1,quiet=True)
    groups={}
    for day,a in states(engine,market,Dynamics.read(parent["models"]["Mixture2"]),128):
        if day<"2025-03":continue
        for c in market.daily[day]:
            if len(c.targets) and len(c.visible)>4:groups.setdefault(int(c.steps>1),(c,a))
    if len(groups)!=2:raise ValueError("Both horizons required")
    maxmean=0.;minmass=1.
    for c,a in groups.values():
        n=PRECISION["reference"]
        v=fit_candidates(engine,a,c,paths=n["fit_paths"],seed=n["seed"])["flexible"]
        if c.steps==1:
            native=engine._price(v,1,array([-1.]),128,1069)[0]
            np.testing.assert_allclose(native,1.,rtol=0,atol=2.e-14)
        first,curves=conditioned(engine,c,v,cfg,"Mixture2",n)
        changed=deepcopy(c)
        changed.targets=Observations(c.targets.strike+3.,c.targets.bid+400.,c.targets.ask+415.)
        second,perturbed=conditioned(engine,changed,v,cfg,"Mixture2",n)
        np.testing.assert_array_equal(first.grid,second.grid)
        for key in curves:
            np.testing.assert_array_equal(curves[key],perturbed[key])
            slopes=np.diff(curves[key])/np.diff(first.grid)
            mass=np.diff(np.r_[0.,slopes,1.])
            minmass=min(minmass,float(mass.min()))
            maxmean=max(maxmean,float(abs(mass@first.grid-1)))
            if mass.min()<-1.e-6 or abs(mass.sum()-1)>1.e-8 or maxmean>1.e-8:
                raise ValueError("Invalid terminal probability or first moment")
            np.testing.assert_allclose(first.points(curves[key],c.targets.strike),
                [first.points(curves[key],[k])[0] for k in c.targets.strike],atol=1.e-10,rtol=0.)
    for month,r in cfg["monthly"].items():
        if max(r["last_development_quote"], r["last_fourth_mask_quote"])>=month+'-01':raise ValueError("Future vintage in calibration")
    return {"heldout_perturbation":"passed","maturity_groups":len(groups),"max_mean_error":maxmean,
            "minimum_mass":minmass,"monthly_cutoffs_verified":len(cfg["monthly"])}
