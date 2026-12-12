"""Recalibrate both estimators with identical information and smoothing coefficients."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from .accuracy import frozen
from .acquire import write_csv
from .books import ROOT
from .component_api import load_components
from .components import VarianceComponents
from .curves6 import books
from .experiment import prepare_states
from .folds6 import NAMES, after_fit
from .learn6 import read_fit
from .pricing6 import at, price_inputs, smile, combine
from .progress import Progress
from .sobol7 import PairedSobol, Stratified
from .surface_api import PRECISION, load_surface
from .trial6 import META

POLICIES = ("raw", "common")
VERSIONS = ("v06", "v07")
FIELDS = META + [f"{version}_{p}_{name}" for version in VERSIONS for p in POLICIES for name in NAMES]


def run_one(args):
    version, model, backend, quiet, root, start, stop, mask, seed = args
    engine_cls = Stratified if version == "v07" else PairedSobol
    ctrl, prior = load_components(), frozen()
    surface, cfg = load_surface(), read_fit()
    num = dict(PRECISION["high"], seed=seed)
    key = "TwoSpeed" if model == "AfterFit" else model
    curve = after_fit if model == "AfterFit" else price_inputs
    with threadpool_limits(1), engine_cls(backend) as e:
        m, cs, end = books(e, mask, root, start, stop)
        pg = Progress(f"{version} {model} {seed}", len(cs), not quiet, "books")
        history = prepare_states(e, m, VarianceComponents(**ctrl["chosen"]), num, prior, key, end)
        labels, values = [], []
        for j, c in enumerate(cs, 1):
            args = (e, c, history) + (() if model == "AfterFit" else (model,))
            g, base, g0, old = curve(*args, num, prior, ctrl, surface)
            smooth = smile(e, c, g, [base], cfg)[0]
            x, y = combine(g, smooth, g0, old)
            t = c.targets
            prices = np.column_stack((at(c, g, base, t.strike), at(c, x, y, t.strike)))
            np.testing.assert_allclose(prices[:, 1], .75*at(c, g0, old, t.strike)
                                       + .25*at(c, g, smooth, t.strike), atol=1e-9, rtol=1e-11)
            values.append(prices)
            labels.extend([c.day, c.series, c.steps, int(k), b, a, c.forward, c.discount]
                          for k, b, a in zip(t.strike, t.bid, t.ask))
            pg.update(j, c.day)
    return labels, np.concatenate(values), e.name


def panel(out, backend, workers, quiet, *, pilot=False, mask=None):
    from .pilot6 import extend
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    root, start, stop = ROOT, None, None
    if pilot:
        root = extend(out/"projected")
        start, stop = "2026-12-11", "2026-12-12"
    elif mask is not None:
        start, stop = "2026-01-01", "2026-12-01"
    # Both Gaussian controls use exactly the same non-mixture path on either engine.
    pairs = [(v, n) for n in ("TwoSpeed", "AfterFit", "Collapsed", "OneSpeed", "HN", "HT")
             for v in VERSIONS if v == "v07" or n not in ("HN", "HT")]
    jobs = [(v, n, backend, quiet, root, start, stop, mask, PRECISION["high"]["seed"]) for v, n in pairs]
    if workers == 1:
        results = [run_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs)), mp_context=get_context("spawn")) as pool:
            results = list(pool.map(run_one, jobs))
    labels = results[0][0]
    if not all(r[0] == labels for r in results):
        raise ValueError("Contract-date alignment failed")
    by_id = {key: r[1] for key, r in zip(pairs, results)}
    for n in ("HN", "HT"):
        by_id["v06", n] = by_id["v07", n]
    estimates = np.column_stack([by_id[v, n][:, j] for v in VERSIONS
                                 for j in range(len(POLICIES)) for n in NAMES])
    write_csv(out/"prices.csv.gz", FIELDS, [lab+list(vals) for lab, vals in zip(labels, estimates)])
    return results[0][2]


SEEDS = (7841, 1069, 15217, 45053)


def additional_seeds(out, backend, workers, quiet):
    """Independent recalibrations of TwoSpeed, including the historical state filter."""
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    keys = [(seed, v) for seed in SEEDS[1:] for v in VERSIONS]
    jobs = [(v, "TwoSpeed", backend, quiet, ROOT, None, None, None, seed) for seed,v in keys]
    if workers == 1:
        results = [run_one(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs)), mp_context=get_context("spawn")) as pool:
            results = list(pool.map(run_one, jobs))
    labels = results[0][0]
    if not all(r[0] == labels for r in results):
        raise ValueError("Unmatched scrambles")
    fields = META + [f"s{seed}_{v}_{p}" for seed,v in keys for p in POLICIES]
    estimates = np.column_stack([r[1] for r in results])
    write_csv(out/"seeds.csv.gz", fields, [lab+list(vals) for lab, vals in zip(labels, estimates)])
    return results[0][2]
