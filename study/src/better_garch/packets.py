"""Build numerical priors once per book for repeated hyperparameter evaluation."""
from dataclasses import dataclass

import numpy as np

from .density import make_prior,strike_grid
from .progress import Progress
from .snapshot import fit_candidates
from .temporal import Dynamics,states

NAMES=("HN","HT","Mixture2")


@dataclass
class Packet:
    chain: object
    grid: np.ndarray
    priors: dict
    guides: dict | None = None


def packet_stream(engine,market,chosen,*,start,end,fit_paths,curve_paths,state_paths,seed,quiet=False):
    cfg={n:Dynamics.read(chosen["models"][n]) for n in NAMES}
    states_by={n:{d:a for d,a in states(engine,market,cfg[n],paths=state_paths,seed=seed,end=end) if d>=start} for n in NAMES}
    days=[d for d in market.days if start<=d<end]
    pg=Progress("Native GARCH priors on common books",len(days),not quiet,"sessions")
    for i,day in enumerate(days,1):
        for c in market.daily[day]:
            if not len(c.targets):continue
            grid=strike_grid(c)
            priors={}
            guides={}
            for name in NAMES:
                a=fit_candidates(engine,states_by[name][day],c,paths=fit_paths,seed=seed)["flexible"]
                priors[name]=make_prior(engine,a,c,grid,curve_paths,seed)
                from .guide import shape_bank,fit_guide
                bank=shape_bank(engine,c,a,grid,priors[name],fit_paths,seed)
                guides[name]=fit_guide(engine,c,grid,bank)
            yield Packet(c,grid,priors,guides)
        pg.update(i,day)
