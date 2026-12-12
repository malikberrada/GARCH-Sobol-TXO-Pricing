"""Fixed-state TXO ablations and a structural check of the four pricing mechanisms."""
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from better_garch.accuracy import frozen
from better_garch.cli import save
from better_garch.component_api import collapse,initial_states,load_components,raw_price,state_stream
from better_garch.components import VarianceComponents
from better_garch.engine import Engine,array
from better_garch.market import Market
from better_garch.progress import Progress
from better_garch.surface_api import PRECISION
from better_garch.validation4 import component_checks


def controls(a):
    normal = a.copy()
    normal[13] = 0.
    symmetric = a.copy()
    # Absorb the expected leverage square into persistence before removing the cross term.
    symmetric[1] += a[2]*a[3]**2
    symmetric[3] = 0.
    deterministic = a.copy()
    deterministic[11] = 0.
    fixed = deterministic.copy()
    fixed[6:8] = 0.
    return {"TwoSpeed":a, "gaussian":normal, "symmetric_transition":symmetric,
            "one_transition_speed":collapse(a), "no_future_premium_noise":deterministic,
            "unit_variance_ratio":fixed}


def experiment(engine):
    cfg = load_components()
    spec = VarianceComponents(**cfg["chosen"])
    num = PRECISION["high"]
    m = Market(engine,end="2026-12-11")
    hist = {n:dict(state_stream(engine,m,n,spec,num,frozen())) for n in ("OneSpeed","TwoSpeed")}
    books = [c for day in m.days if day>="2026" for c in m.daily[day] if len(c.targets)]
    bar = Progress("Ablate one mechanism per forecast, fixed initial state",len(books),True,"books")
    errors = []
    steps = []
    for i,c in enumerate(books,1):
        prior,_ = initial_states({n:h[c.day] for n,h in hist.items()},"TwoSpeed",cfg)
        params = controls(prior)
        k = array(c.targets.strike/c.forward)
        prices = np.stack([raw_price(engine,c,a,num,k) for a in params.values()],axis=1)
        errors.extend(prices-c.targets.mid[:,None])
        steps.extend([c.steps]*len(k))
        bar.update(i,c.day)
    errors = np.array(errors)
    steps = np.array(steps)
    result = {}
    for label, mask in (("all",steps>0),("1",steps==1),("2-5",steps>1)):
        rmse = np.mean(errors[mask]**2,axis=0)**.5
        result[label] = {"quotes":int(mask.sum()), "rmse":dict(zip(params,map(float,rmse)))}
    return {"structural":component_checks(engine),"diagnostic_only":True,
            "cohort":"regular_combined", "mode":"prior", "fixed_initial_state":result}


if __name__=="__main__":
    with Engine("cpu") as engine, threadpool_limits(limits=1,user_api="blas"):
        output = experiment(engine)
        dest = BASE/"results_v4"
        dest.mkdir(exist_ok=True)
        save(dest/"mechanisms.json",output)
        print(output["fixed_initial_state"])
