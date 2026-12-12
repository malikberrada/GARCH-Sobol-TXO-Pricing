"""Independent quadrature checks and a four-way comparison of scrambled Sobol estimators."""
from pathlib import Path
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits

from .acquire import write_csv
from .cli import save
from .component_api import collapse
from .convergence import BUDGETS, REF, REFSEEDS, SEEDS, scenarios, write_table
from .engine import Engine, array
from .progress import Progress
from .sobol7 import METHODS, PairedSobol, Stratified, full_grid
from .validation5 import gauss2

GROUPS = {"original": SEEDS, "additional": tuple(range(90001, 90013))}
K = array([.93, .95, .97, .98, .99, 1.])
FWD = 40000.


def validate(backend="cpu"):
    mass_error = quad_error = gh_gap = nested = control = device_gap = 0.
    for t in (2, 3, 4, 5, 10):
        m = min(4, t-1)
        for n in (16, 128, 512, 8192):
            grid = full_grid(t, n, 291)
            flags = grid[:, 2::3]
            forced = flags[:, :m]
            if not (np.all(np.abs(forced)>1) and np.all((flags[:, m:]>=0)&(flags[:, m:]<=1))):
                raise AssertionError("Invalid forced indicators")
            for p in (.003, .035, .15, .5, .95):
                weights = np.prod(abs(forced)*np.where(forced<0, p, 1-p), axis=1)
                mass_error = max(mass_error, abs(float(weights.mean())-1))
    k = array([.93, .97, .99, 1., 1.02])
    with Stratified(backend) as e, Stratified("cpu") as cpu, PairedSobol("cpu") as old:
        for _, t, a in scenarios():
            if t == 2:
                ref = gauss2(a, k, 96)
                gh_gap = max(gh_gap, float(np.max(abs(ref-gauss2(a, k, 64)))))
                vals = [e._price(a, 2, k, 32768, seed) for seed in (131, 491, 1373, 9173)]
                quad_error = max(quad_error, float(np.max(abs(ref-np.mean(vals, axis=0)))))
                if a[16] == a[17]:
                    for h in (1, 2):
                        d = e._price(a, h, k, 2048, 7)-e._price(collapse(a), h, k, 2048, 7)
                        nested = max(nested, float(np.max(abs(d))))
            for v in (a, collapse(a)):
                if e.gpu:
                    d = e._price(v, t, k, 4096, 313)-cpu._price(v, t, k, 4096, 313)
                    device_gap = max(device_gap, float(np.max(abs(d))))
                gauss = v.copy()
                gauss[13] = 0.
                for par, h in ((v, 1), (gauss, t)):
                    d = old._price(par, h, k, 512, 33)-cpu._price(par, h, k, 512, 33)
                    control = max(control, float(np.max(abs(d))))
    stats = dict(stratum_mass_error=mass_error, max_quad_error_per_forward=quad_error,
                 gauss_hermite_64_vs_96=gh_gap, nested_up_to_two=nested,
                 unchanged_gaussian_or_one_step=control, gpu_vs_cpu=device_gap if backend == "cuda" else None)
    if (not all(np.isfinite(x) for x in stats.values() if x is not None) or
            mass_error>1e-12 or quad_error>5e-6 or gh_gap>1e-6 or nested>1e-12 or
            device_gap>1e-10 or control != 0.):
        raise AssertionError(stats)
    return stats


def reference(backend):
    """Rebuild the two independent v0.6 high-budget reference estimates."""
    rows, targets = [], {}
    with PairedSobol(backend) as prev, Engine(backend) as base:
        for label, t, a in scenarios():
            old = np.stack([prev._price(a, t, K, REF, seed)*FWD for seed in REFSEEDS])
            alt = np.stack([base._price(a, t, K, REF, seed+100000)*FWD for seed in REFSEEDS])
            y = np.stack((old.mean(0), alt.mean(0)))
            targets[label, t] = y
            for j, k in enumerate(K):
                rows.append(dict(case=label, steps=t, k=k, mean=y[0,j],
                                 se=old[:,j].std(ddof=1)/np.sqrt(len(old)), ordinary=y[1,j]))
    return rows, targets


def numerics(out, backend="cpu", quiet=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    metrics, details, timing, strata = [], [], [], []
    pg = Progress("Two independent numerical references and four estimators",
                  1+len(GROUPS)*len(BUDGETS)*len(METHODS), not quiet, "tasks")
    with threadpool_limits(1):
        rows, targets = reference(backend)
        pg.update(1, "reference", True)
        for group, seeds in GROUPS.items():
            for n in BUDGETS:
                for method in METHODS:
                    errors, elapsed = [], []
                    with Stratified(backend, method=method) as engine:
                        for label, t, a in scenarios():
                            prices = []
                            for seed in seeds:
                                val = engine._price(a, t, K, n, seed)*FWD
                                if not np.isfinite(val).all():
                                    raise FloatingPointError("Nonfinite valuation")
                                prices.append(val)
                                errors.append((val-targets[label, t])**2)
                                details.append([group, n, method, label, t, seed, *val])
                                start = perf_counter()
                                engine._price(a, t, K, n, seed)
                                elapsed.append((perf_counter()-start)*1000.)
                            strata.append(dict(group=group, paths=n, method=method,
                                case=label, steps=t,
                                rmse=float(np.sqrt(np.mean((prices-targets[label,t][0])**2)))))
                    rmse = np.sqrt(np.mean(errors, axis=(0,2)))
                    metrics.append(dict(group=group, paths=n, method=method,
                                        rmse=rmse[0], rmse_ordinary_ref=rmse[1]))
                    timing.append(dict(group=group, paths=n, method=method,
                                       warm_median_ms=np.median(elapsed), warm_p90_ms=np.quantile(elapsed, .90)))
                    pg.update(1+len(metrics), f"{group} {n} {method}")
    write_table(out/"reference.csv", rows)
    write_table(out/"metrics.csv", metrics)
    write_table(out/"scenarios.csv", strata)
    write_table(out/"timings.csv", timing)
    write_csv(out/"prices.csv.gz", ["group","paths","method","case","steps","seed",*K], details)
    high = {(x["group"], x["method"]): x for x in metrics if x["paths"] == 16384}
    summary = dict(backend=backend, reference_paths=REF, reference_seeds=list(REFSEEDS),
                   series={k:list(v) for k,v in GROUPS.items()}, gain_pct={})
    for group in GROUPS:
        best = high[group, "stratified"]
        summary["gain_pct"][group] = {}
        for control in ("sobol", "stratified_anti"):
            baseline = high[group, control]
            gains = {k:100*(1-best[k]/baseline[k]) for k in ("rmse", "rmse_ordinary_ref")}
            summary["gain_pct"][group][control] = gains
    save(out/"summary.json", summary)
    return summary
