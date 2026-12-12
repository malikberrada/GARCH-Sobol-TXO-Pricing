"""Paired TXO errors, date-block inference and replays with four seeds."""
import json
from pathlib import Path

import numpy as np

from .cli import save
from .convergence import write_table
from .forward_test import digest
from .panel7 import FIELDS, META, NAMES, POLICIES, SEEDS, VERSIONS
from .robust import BLOCKS, resample
from .score6 import score, MODES
from .short_panel import compressed_csv
from .surface_api import PRECISION
from .books import ROOT


def record(out, engine, scope):
    out = Path(out)
    name = "seeds.csv.gz" if scope == "stability" else "prices.csv.gz"
    save(out/"run.json", dict(version="0.7.0", scope=scope, engine=engine,
          precision=PRECISION["high"], fit_sha256=digest(ROOT/"fit6.json"),
          prices_sha256=digest(out/name), seeds=list(SEEDS) if scope=="stability" else [SEEDS[0]]))


def checked(out, scope):
    info = json.loads((out/"run.json").read_bytes())
    path = out/("seeds.csv.gz" if scope == "stability" else "prices.csv.gz")
    if (info["scope"] != scope or info["version"]!="0.7.0" or
            info["prices_sha256"] != digest(path) or info["precision"] != PRECISION["high"] or
            info["fit_sha256"] != digest(ROOT/"fit6.json") or
            info["seeds"] != (list(SEEDS) if scope=="stability" else [SEEDS[0]])):
        raise ValueError("Changed input, seed, fit or price file")
    return list(compressed_csv(path)), info["engine"]


def compare_dates(mode_loss, date_index, target):
    """One family for the raw and corrected comparison with the previous estimator."""
    cols, pairs = [], []
    for mode, x in mode_loss.items():
        ss = np.zeros((int(date_index.max())+1, 2))
        np.add.at(ss, date_index, x*x)
        cols.append(ss)
        pairs.append((mode, "v06_TwoSpeed"))
    results = []
    for block in BLOCKS:
        results.extend(resample(np.column_stack(cols), block, pairs=pairs,
                      ia=list(range(1, 2*len(cols), 2)), ib=list(range(0, 2*len(cols), 2))))
    write_table(target, results)
    return results


def analyze(out, scope):
    out = Path(out)
    rows, _ = checked(out, scope)
    if not rows or list(rows[0]) != FIELDS:
        raise ValueError("Unsupported columns")
    dates, ix = np.unique([r["date"] for r in rows], return_inverse=True)
    count = (len(rows), len(dates), len({(r["date"], r["series"]) for r in rows}))
    bounds = (dates[0], dates[-1])
    if scope == "main":
        if count != (3377, 207, 305) or bounds != ("2026-01-02", "2026-12-10"):
            raise ValueError("Incorrect main sample")
    elif scope != "pilot" or count != (9, 1, 2) or bounds != ("2026-12-11",)*2:
        raise ValueError("Incorrect separate sample")
    mid = np.array([.5*(float(r["bid"])+float(r["ask"])) for r in rows])
    spread = np.array([float(r["ask"])-float(r["bid"]) for r in rows])
    h = np.array([int(r["steps"]) for r in rows])
    info, stats, by_step, errors = {}, [], [], {}
    for version in VERSIONS:
        # Reuse the original masking checks and the five matched model controls.
        subset = [["reserve"]+[r[q] for q in META]+
                  [float(r[f"{version}_{p}_{n}"]) for p in MODES for n in NAMES] for r in rows]
        info[version] = score(subset, out/version, True)
        for mode in POLICIES:
            for model in NAMES:
                y = np.array([float(r[f"{version}_{mode}_{model}"]) for r in rows])
                err = y-mid
                stats.append(dict(version=version, mode=mode, model=model, quotes=len(y), dates=len(dates),
                        rmse=np.sqrt(np.mean(err**2)), mae=np.mean(abs(err)), bias=np.mean(err),
                        inside_pct=100*np.mean(abs(err)<=.5*spread+1e-12)))
                if model == "TwoSpeed":
                    errors[version, mode] = err
    changes = {p:np.column_stack([errors[v,p] for v in VERSIONS]) for p in POLICIES}
    for p, e in changes.items():
        for tag, keep in [("all", h>0), ("2-5", h>=2)]+[(str(i), h==i) for i in range(1,6)]:
            if not keep.any():
                continue
            old, new = np.sqrt((e[keep]**2).mean(axis=0))
            by_step.append(dict(mode=p, steps=tag, quotes=int(keep.sum()), dates=len(np.unique(ix[keep])),
                                rmse_v06=old, rmse_v07=new, gain_pct=100*(1-new/old)))
    write_table(out/"metrics.csv", stats)
    write_table(out/"by_step.csv", by_step)
    if scope=="main":
        intervals = compare_dates(changes, ix, out/"vs_v06.csv")
        info["positive_all_blocks"] = {p: all(bool(x["positive"]) for x in intervals
                                           if x["mode"]==p) for p in POLICIES}
    save(out/"decision.json", info)
    return [r for r in by_step if r["steps"]=="all"]


def stability(root):
    root = Path(root)
    main, name = checked(root/"main", "main")
    out = root/"stability"
    extra, backend = checked(out, "stability")
    if (backend != name or len(extra)!=len(main) or len(main)!=3377 or
            any(x[k]!=y[k] for x,y in zip(extra, main) for k in META)):
        raise ValueError("Inconsistent seed alignment")
    y = np.array([.5*(float(r["bid"])+float(r["ask"])) for r in main])
    dates, ix = np.unique([r["date"] for r in main], return_inverse=True)
    table, changes = [], {}
    for mode in POLICIES:
        first = np.array([[float(r[f"{v}_{mode}_TwoSpeed"]) for v in VERSIONS] for r in main])
        other = [np.array([[float(r[f"s{seed}_{v}_{mode}"]) for v in VERSIONS]
                           for r in extra]) for seed in SEEDS[1:]]
        all_prices = np.stack([first, *other])
        if not np.isfinite(all_prices).all() or np.min(all_prices)<0:
            raise ValueError("Invalid price in seed study")
        avg = all_prices.mean(axis=0)
        changes[mode] = avg-y[:,None]
        for tag, px in zip([*map(str, SEEDS), "mean_price"], [*all_prices, avg]):
            old, new = np.sqrt(np.mean((px-y[:,None])**2, axis=0))
            table.append(dict(mode=mode, seed=tag, quotes=len(y), dates=len(dates),
                              rmse_v06=old, rmse_v07=new, gain_pct=100*(1-new/old)))
    write_table(out/"metrics.csv", table)
    compare_dates(changes, ix, out/"vs_v06.csv")
    return table
