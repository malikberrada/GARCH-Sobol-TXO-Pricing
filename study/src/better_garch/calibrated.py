"""Recover the causal fitted state at a quoted TXO close for reuse in Python."""
import json
from dataclasses import dataclass
from pathlib import Path

from .engine import HestonNandi, Risk, pack
from .progress import Progress
from .study import DATA, Panel, advance, from_dict, physical_for, unconditional


@dataclass(frozen=True)
class FittedState:
    day: str
    physical: HestonNandi
    risk: Risk
    next_variance: float
    fast: float
    slow: float

    def price(self, engine, forward, strikes, steps, discount=1., side="put", paths=2048, seed=1069):
        """European premium in the same units as the supplied forward and strikes."""
        return engine.price(self.physical,self.risk,next_variance=self.next_variance,
                            fast=self.fast,slow=self.slow,forward=forward,strikes=strikes,
                            steps=steps,discount=discount,side=side,paths=paths,seed=seed)


def state_at_close(engine, day, model="Better", *, data=DATA, params=None, score_paths=256, seed=1069,
                   quiet=True, panel=None):
    """Reconstruct h[t+1] with today's return; option scores stop at the previous session."""
    data=Path(data)
    chosen=json.loads(Path(params or data/"frozen.json").read_text(encoding="utf-8"))
    if model not in chosen["models"]:
        raise KeyError("Model choices: "+", ".join(chosen["models"]))
    if score_paths<2 or score_paths&(score_paths-1):
        raise ValueError("score_paths must be a power of two >= 2")
    panel=panel or Panel(engine,data,quiet)
    if day not in panel.days: raise ValueError("Date outside the observed option sessions")
    sp=from_dict(chosen["models"][model]["spec"])
    physical=physical_for(HestonNandi(**chosen["physical"]),sp)
    first=unconditional(physical)
    prior=engine.variance_path(physical,first,panel.excess[:panel.date_index[day]])
    def variance(d):
        i=panel.date_index[d]
        return first if i==0 else prior[i-1]
    fast=slow=0.
    days=[d for d in panel.days if d<day]
    pg=Progress("Reconstruct option score",len(days),not quiet,"sessions")
    for i,dt in enumerate(days,1):
        b=panel.measures[dt]
        a=pack(physical,sp.risk,variance(dt),fast,slow)
        score=advance(engine,a,sp.risk,sp,b,score_paths,seed) if b is not None else 0.
        fast=sp.risk.fast_persistence*fast+sp.risk.fast_noise*score
        slow=sp.risk.slow_persistence*slow+sp.risk.slow_noise*score
        pg.update(i,dt)
    return FittedState(day,physical,sp.risk,variance(day),fast,slow)
