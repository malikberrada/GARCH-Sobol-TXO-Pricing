"""Two positive asymmetric variance components with an independently shocked variance-risk ratio."""
from dataclasses import asdict, dataclass
import math

import numpy as np

from .accuracy import frozen
from .engine import array, pack
from .progress import Progress
from .study import Spec, advance, unconditional
from .temporal import Dynamics


@dataclass(frozen=True)
class VarianceComponents:
    fast_persistence: float
    slow_persistence: float
    slow_weight: float
    risk_level_offset: float = 0.0

    def rates(self, physical):
        rho = physical.beta + physical.alpha * physical.gamma ** 2
        if not (0 < self.fast_persistence < self.slow_persistence < 1 and
                0 < self.slow_weight < 1 and 0 < rho < 1 and math.isfinite(self.risk_level_offset)):
            raise ValueError("Two ordered stationary persistence parameters and a positive mixing weight are required")
        rates = [(1-r)/(1-rho) for r in (self.fast_persistence, self.slow_persistence)]
        if min(1-rate*(1-physical.beta) for rate in rates) < 0:
            raise ValueError("The requested persistence would produce a negative variance coefficient")
        return rates

    def record(self):
        return asdict(self)


def parent_dynamics():
    return Dynamics.read(frozen()["models"]["Mixture2"])


def component_vector(dynamics, spec, fast_h, slow_h, risk_state=0.):
    w = spec.slow_weight
    rates = spec.rates(dynamics.physical)
    h = (1-w)*fast_h + w*slow_h
    if not np.isfinite([h,fast_h,slow_h,risk_state]).all() or min(fast_h,slow_h)<=0:
        raise ValueError("Invalid conditional component variances")
    a = pack(dynamics.physical, dynamics.risk,h,risk_state,0.)
    a[6] += spec.risk_level_offset
    return array([*a,fast_h,slow_h,*rates,w])


def component_history(engine, market, dynamics, spec):
    h0 = unconditional(dynamics.physical)
    initial = component_vector(dynamics,spec,h0,h0)
    out = np.empty((len(market.excess)+1,2))
    out[0] = h0
    engine.cpu.bg_component_filter(initial,array(market.excess),len(market.excess),out[1:])
    return out


def after_close(engine, params, dynamics, book, paths, seed):
    r=dynamics.risk
    score=advance(engine,params,r,Spec(1.,r,dynamics.error_sd,dynamics.correlation),book,paths,seed) if book is not None else 0.
    return float(r.fast_persistence*params[7] + r.fast_noise*score)


def component_states(engine,market,spec,paths,seed,*,end="2027",quiet=True,dynamics=None):
    dynamics = dynamics or parent_dynamics()
    hist = component_history(engine,market,dynamics,spec)
    fast = 0.
    days=[d for d in market.days if d<end]
    bar=Progress("Filter fast and slow physical variances and the option risk premium",len(days),not quiet,"sessions")
    for j,d in enumerate(days,1):
        hf,hs=hist[market.date_index[d]]
        a=component_vector(dynamics,spec,hf,hs,fast)
        if abs(a[6]+a[7])>7:raise FloatingPointError("Unstable variance premium")
        bar.update(j,d)
        yield d,a
        fast=after_close(engine,a,dynamics,market.measures[d],paths,seed)


def impulse(spec,days=(0,1,2,5,10,21,63)):
    # Expected extra physical variance after a shock at the unconditional state.
    # A simultaneous unit news shock contributes loadings proportional to alpha_j.
    a,b = spec.rates(parent_dynamics().physical)
    wf,ws = (1-spec.slow_weight)*a,spec.slow_weight*b
    return {str(d):float((wf*spec.fast_persistence**d+ws*spec.slow_persistence**d)/(wf+ws)) for d in days}
