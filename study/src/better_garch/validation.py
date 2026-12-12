"""Checks on the entire pricing slice and isolation of masked observations."""
from copy import deepcopy

import numpy as np

from .accuracy import frozen
from .market import Market, Observations
from .snapshot import Smile, fit_candidates
from .temporal import Dynamics, states


def verify_slice(engine):
    params = frozen()
    market = Market(engine,end="2025-04-01",fold=1,quiet=True)
    cfg = Dynamics.read(params["models"]["Mixture2"])
    samples = {}
    for day,a in states(engine,market,cfg):
        if day < "2025-03":continue
        for chain in market.daily[day]:
            if len(chain.targets) and len(chain.visible)>=5:
                samples.setdefault(int(chain.steps>1),(chain,a))
    if len(samples)!=2: raise ValueError("Missing expected sample horizons")
    lowest,highest,min_change=1.,0.,1.
    for h,(chain,a) in samples.items():
        def construct(c):
            fit=fit_candidates(engine,a,c)["flexible"]
            smile=Smile(engine,c,fit)
            return smile,smile.combined_curve(params["corrections"]["Mixture2"]["2-5" if h else "1"])
        smile,curve=construct(chain)
        slopes=np.diff(curve)/np.diff(smile.full_grid)
        lowest=min(lowest,float(slopes.min()))
        highest=max(highest,float(slopes.max()))
        min_change=min(min_change,float(np.diff(slopes).min()))
        assert slopes.min()>=-1.e-9 and slopes.max()<=1+1.e-9 and np.diff(slopes).min()>=-1.e-8
        assert abs(curve[0])<1.e-14 and abs(curve[-1]-2.)<1.e-12
        atoms=np.diff(np.r_[0.,slopes,1.])
        np.testing.assert_allclose([atoms.sum(),smile.full_grid@atoms],[1.,1.],atol=1.e-10)
        altered=deepcopy(chain)
        altered.targets=Observations(chain.targets.strike,chain.targets.bid+500.,chain.targets.ask+501.)
        _,changed=construct(altered)
        np.testing.assert_array_equal(changed,curve)
        strikes=chain.targets.strike
        for k,v in zip(strikes,smile.price_curve(curve,strikes)):
            np.testing.assert_allclose(smile.price_curve(curve,[k])[0],v,atol=1.e-11)
    return {"slices":len(samples),"minimum_slope":lowest,"maximum_slope":highest,
            "minimum_change_of_slope":min_change,"normalized_mean":1,"target_perturbation_check":"passed"}
