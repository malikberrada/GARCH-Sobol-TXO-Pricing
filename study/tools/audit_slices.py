"""Check all test-date Better-GARCH closing marginals and the raw-data strike split."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from better_garch.accuracy import frozen
from better_garch.books import ROOT
from better_garch.engine import Engine
from better_garch.market import Market, make_chain, strike_group
from better_garch.progress import Progress
from better_garch.snapshot import Smile, fit_candidates
from better_garch.temporal import Dynamics, states


def audit(engine,quiet=False):
    chosen=frozen()
    market=Market(engine,end="2026-12-01",quiet=quiet)
    cfg=Dynamics.read(chosen["models"]["Mixture2"])
    tested=0
    extreme={"min_slope":1.,"max_slope":0.,"min_slope_increment":1.,"max_mass_error":0.,"max_mean_error":0.}
    pg=Progress("Verify terminal risk-neutral marginals",sum(d>="2026" for d in market.days),not quiet,"sessions")
    idx=0
    raw_key=None
    for d,params in states(engine,market,cfg):
        if d<"2026": continue
        for c in market.daily[d]:
            if not len(c.targets): continue
            a=fit_candidates(engine,params,c)["flexible"]
            smile=Smile(engine,c,a)
            curve=smile.combined_curve(chosen["corrections"]["Mixture2"]["1" if c.steps==1 else "2-5"])
            slopes=np.diff(curve)/np.diff(smile.full_grid)
            atoms=np.diff(np.r_[0.,slopes,1.])
            extreme["min_slope"]=min(extreme["min_slope"],float(slopes.min()))
            extreme["max_slope"]=max(extreme["max_slope"],float(slopes.max()))
            extreme["min_slope_increment"]=min(extreme["min_slope_increment"],float(np.diff(slopes).min()))
            extreme["max_mass_error"]=max(extreme["max_mass_error"],float(abs(atoms.sum()-1.)))
            extreme["max_mean_error"]=max(extreme["max_mean_error"],float(abs(atoms@smile.full_grid-1.)))
            assert min(atoms)>=-1.e-7 and extreme["max_mean_error"]<1.e-8
            tested+=1
            if raw_key is None: raw_key=(d,c.series)
        idx+=1
        pg.update(idx,d)
    day,series=raw_key
    with gzip.open(ROOT/"books.csv.gz","rt") as f:
        raw=[r for r in csv.DictReader(f) if (r["date"],r["series"])==raw_key]
    spot=market.spot[market.date_index[day]]
    before=make_chain(engine,day,series,raw,spot,None)
    count=0
    for row in raw:
        if strike_group(int(row["strike"]))==-1:
            # Perturb both sides of every hidden strike before parities and anchor selection.
            for col in ("put_bid","call_bid"): row[col]="700"
            for col in ("put_ask","call_ask"): row[col]="701"
            count+=1
    after=make_chain(engine,day,series,raw,spot,None)
    assert count>0 and before.forward==after.forward
    for field in ("anchors","visible"):
        for value in ("strike","bid","ask"):
            np.testing.assert_array_equal(getattr(getattr(before,field),value),getattr(getattr(after,field),value))
    np.testing.assert_array_equal(before.measure.log_iv,after.measure.log_iv)
    return {"test_slices":tested,**extreme,"altered_raw_reserved_strikes_in_probe":count,
            "forward_anchor_and_score_isolation":"verified","numerics":"reference"}

if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("--out",type=Path,required=True)
    opt=args.parse_args()
    with Engine("cpu") as e:
        opt.out.write_text(json.dumps(audit(e),indent=2),encoding="utf-8")
