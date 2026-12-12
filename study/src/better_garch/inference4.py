"""Price loss and term-structure diagnostics on held-out TXO books."""
from collections import defaultdict
import math

import numpy as np

from .component_api import MODES
from .progress import Progress

CONTROLS = ("HN", "HT", "OneSpeed", "Legacy03", "Collapsed")
NAMES = ("HN", "HT", "OneSpeed", "Legacy03", "TwoSpeed", "Collapsed")
META = ("date", "series", "expiry", "steps", "strike", "forward", "discount",
        "bid", "ask", "anchors", "wide_anchors", "asof")
COLS = [name+"_"+mode for name in NAMES for mode in MODES] + ["TwoSpeed_raw_prior", "TwoSpeed_raw_local"]
BOOT = {"repeats": 5000, "seed": 404991, "block": 5, "short_sample_block": 2}
MARGIN = 1.0


def metrics(errors):
    return {key:dict(zip(COLS, map(float, values))) for key, values in (
        ("rmse", np.sqrt(np.mean(errors**2, axis=0))),
        ("mae", np.mean(abs(errors), axis=0)),
        ("bias", np.mean(errors, axis=0)))}


def paired(dates, errors, quiet=False):
    """Circular moving blocks of session dates, retaining all quotes and both models."""
    days, index = np.unique(dates, return_inverse=True)
    n = len(days)
    counts = np.bincount(index)
    ss = np.zeros((n, len(COLS)))
    np.add.at(ss, index, errors**2)
    rmse = np.sqrt(ss.sum(axis=0)/len(index))
    block = BOOT["short_sample_block"] if n < 20 else BOOT["block"]
    draws = []
    if n >= 3:
        rng = np.random.default_rng(BOOT["seed"])
        size = BOOT["repeats"]
        bar = Progress("Paired price or term errors", size, not quiet, "resamples")
        for start in range(0, size, 100):
            offset = rng.integers(n, size=(min(100, size-start), math.ceil(n/block)))
            sample = ((offset[:,:,None]+np.arange(block))%n).reshape(len(offset),-1)[:,:n]
            draws.append(np.sqrt(ss[sample].sum(axis=1)/counts[sample].sum(axis=1)[:,None]))
            bar.update(start+len(offset))
        draws = np.concatenate(draws)
    out = {}
    for mode in MODES:
        a = COLS.index("TwoSpeed_"+mode)
        for model in CONTROLS:
            b = COLS.index(model+"_"+mode)
            ci, delta = None, None
            if len(draws) and (draws[:,b]>0).all():
                ci = np.quantile(100*(1-draws[:,a]/draws[:,b]),[.025,.975]).tolist()
                delta = np.quantile(draws[:,b]-draws[:,a],[.025,.975]).tolist()
            out[model+"_"+mode] = {
                "gain_pct":float(100*(1-rmse[a]/rmse[b])) if rmse[b]>0 else None,
                "gain_pct_CI95":ci, "difference_CI95":delta, "block":block if len(draws) else None,
                "days_lower_SSE":int((ss[:,a]<ss[:,b]).sum())}
    return out


def summarize(rows, quiet=False):
    if not rows:
        raise ValueError("No eligible quotes in this cohort")
    days = np.array([r[0] for r in rows])
    steps = np.array([r[3] for r in rows])
    quarters = np.array([(int(day[5:7])-1)//3+1 for day in days])
    bid, ask = np.array([r[7:9] for r in rows]).T
    prices = np.array([r[len(META):] for r in rows], dtype=float)
    if prices.shape != (len(rows), len(COLS)) or not np.isfinite(prices).all():
        raise ValueError("Incomplete or non-finite price vector")
    errors = prices-.5*(bid+ask)[:,None]
    masks = {"all":steps>0, "1":steps==1, "2-5":(steps>1)&(steps<=5), "6-10":steps>5}
    masks.update({f"Q{q}":quarters==q for q in range(1,5)})
    segments = {}
    for label, mask in masks.items():
        if not mask.any():
            continue
        inside = ((prices[mask]>=bid[mask,None]) & (prices[mask]<=ask[mask,None]))
        segments[label] = {"quotes":int(mask.sum()), "dates":len(np.unique(days[mask])),
                           "inside_pct":dict(zip(COLS,map(float,100*inside.mean(axis=0)))),
                           **metrics(errors[mask])}
    return {"first":min(days), "last":max(days), "books":len({tuple(r[:2]) for r in rows}),
            "segments":segments, "paired":paired(days,errors,quiet)}


def _implied_at_target(engine, rows, target=.98):
    rows = sorted(rows, key=lambda r:r[4])
    ratios = np.array([r[4]/r[5] for r in rows])
    lo, hi = np.searchsorted(ratios,target,side="right")-1, np.searchsorted(ratios,target)
    if lo < 0 or hi >= len(rows) or max(target-ratios[lo],ratios[hi]-target)>.015:
        return None
    def variance(j):
        r = rows[j]
        prices = np.asarray([.5*(r[7]+r[8]), *r[len(META):]])/(r[5]*r[6])
        if not np.all((prices>=0)&(prices<ratios[j])):
            raise ValueError("Invalid normalized OTM put price")
        # The Black price of an OTM put at zero total variance is zero.
        sd = engine.implied_sd(np.full(len(prices),ratios[j]),prices)
        return np.where(prices==0,0.,sd**2)
    weight = 0 if lo==hi else (target-ratios[lo])/(ratios[hi]-ratios[lo])
    total = (1-weight)*variance(lo)+weight*variance(hi)
    return 100*np.sqrt(252*total/rows[0][3])


def term_scores(engine, rows, quiet=False):
    """One pair per date and contrast. Only hidden strikes bracket 98% of each forward."""
    books = defaultdict(list)
    for row in rows:
        books[row[0],row[3],row[1]].append(row)
    eligible = defaultdict(list)
    for (day,steps,series), values in sorted(books.items()):
        vol = _implied_at_target(engine,values)
        if vol is not None:
            eligible[day].append((steps,series,vol))
    result = {}
    for label, cutoff, last in (("1_vs_2_5",1,5), ("1_5_vs_6_10",5,10)):
        pairs = []
        for day, choices in eligible.items():
            front = [b for b in choices if b[0]<=cutoff]
            back = [b for b in choices if cutoff<b[0]<=last]
            if front and back:
                near, far = front[0], back[-1]
                spread = far[2]-near[2]
                pairs.append([day,near[1],far[1],near[0],far[0],*spread])
        if not pairs:
            result[label] = {"dates":0}
            continue
        spreads = np.array([r[5:] for r in pairs])
        errors = spreads[:,1:]-spreads[:,:1]
        result[label] = {"dates":len(pairs), **metrics(errors),
                         "paired":paired([r[0] for r in pairs],errors,quiet),
                         "columns":["day","front","back","front_steps","back_steps","observed",*COLS],
                         "spreads":pairs}
    return result
