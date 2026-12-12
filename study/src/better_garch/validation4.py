"""Mechanism checks independent of the observed test RMSE."""
import math

import numpy as np

from .component_api import load_components
from .components import VarianceComponents, component_vector, impulse, parent_dynamics
from .engine import Engine, array
from .study import unconditional


def component_checks(engine):
    spec = VarianceComponents(**load_components()["chosen"])
    dynamics = parent_dynamics()
    p = dynamics.physical
    h = unconditional(p)
    a = component_vector(dynamics,spec,h,h)
    rates = np.array(spec.rates(p))
    weights = np.array([1-spec.slow_weight,spec.slow_weight])
    rho = 1-rates*(1-p.beta-p.alpha*p.gamma**2)
    np.testing.assert_allclose(rho,[spec.fast_persistence,spec.slow_persistence],atol=1e-14)
    if not (0 < rho[0] < rho[1] < 1):
        raise ValueError("Expected distinct stationary physical components")

    def history(returns):
        result = np.zeros((len(returns),2))
        engine.cpu.bg_component_filter(a,array(returns),len(returns),result)
        state = np.array([h,h])
        for i,ret in enumerate(returns):
            aggregate = state @ weights
            z = (ret-(p.equity_premium-.5)*aggregate)/math.sqrt(aggregate)
            state = state+rates*(p.omega-(1-p.beta)*state+p.alpha*(z-p.gamma*np.sqrt(state))**2)
            np.testing.assert_allclose(result[i],state,rtol=2e-14,atol=1e-17)
        return result

    negative = history([-.03,.01,0.,-.01])[0] @ weights
    positive = history([.03])[0] @ weights
    if not negative > positive > 0:
        raise AssertionError("Leverage response failed")

    k = array([.97,.99,1.])
    def put(parameters,steps):
        return engine._price(parameters,steps,k,8192,7841)

    smile = engine.implied_sd(k,put(a,1))*100*math.sqrt(252)
    gaussian = a.copy()
    gaussian[13] = 0
    flat = engine.implied_sd(k,put(gaussian,1))*100*math.sqrt(252)
    if np.ptp(flat)>1e-7 or not smile[0]>smile[1]>smile[2]:
        raise AssertionError("Invalid one-step skew or Gaussian control")
    mean = engine._price(a,1,array([-1.]),128,7841)[0]
    np.testing.assert_allclose(mean,1.,atol=1e-14,rtol=0.)
    without_shock = a.copy()
    without_shock[11] = 0
    np.testing.assert_array_equal(put(a,1),put(without_shock,1))
    shock_delta = max(abs(put(a,5)-put(without_shock,5)))
    if not (shock_delta>1e-8 and a[11]>0):
        raise AssertionError("Missing independent risk-state shock")

    nested = a.copy()
    nested[18:20] = 1.
    diff = max(float(max(abs(put(nested,t)-put(a[:16],t)))) for t in (1,2,5,10))
    if diff>1.e-12:
        raise AssertionError("Equal variances and unit rates must recover the parent kernel")
    if engine.gpu:
        with Engine("cpu") as cpu:
            for steps in (1,2,5,10):
                reference = cpu._price(a,steps,k,8192,7841)
                np.testing.assert_allclose(put(a,steps),reference,rtol=3e-11,atol=3e-13)
    return {"backend":engine.name, "persistence":rho.tolist(), "initial_variance":h,
            "physical_half_lives":(np.log(.5)/np.log(rho)).tolist(),
            "slow_share_of_initial_shock":float(weights[1]*rates[1]/(weights@rates)),
            "physical_impulse":impulse(spec),
            "next_variance_down_3pct":float(negative), "next_variance_up_3pct":float(positive),
            "forward_moneyness":k.tolist(), "one_step_iv_pct":smile.tolist(),
            "gaussian_iv_pct":flat.tolist(), "one_step_forward_mean":float(mean),
            "risk_state_innovation_sd":float(a[11]),
            "five_step_shock_effect_max_per_unit_forward":float(shock_delta),
            "nested_one_rate_max_abs_error":diff}
