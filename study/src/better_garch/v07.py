"""Reproduce the full-net stratified estimator without changing the sealed 0.5/0.6 studies."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from threadpoolctl import threadpool_limits

from .audit7 import analyze, record, stability
from .books import ROOT
from .cli import save
from .confirm6 import verify as verify_previous
from .curves6 import BASE
from .forward_test import digest
from .panel7 import panel, additional_seeds
from .pricing6 import price6
from .sobol7 import Stratified
from .validation7 import numerics, validate

__version__ = "0.7.0"
__all__ = ["price7", "Stratified", "main", "__version__"]


def price7(engine, day, series, strikes, model="TwoSpeed", side="put", root=ROOT, mode="common"):
    """Price with the same calibration, historical data and 75/25 smile as v0.6."""
    if not isinstance(engine, Stratified) or engine.method != "stratified":
        raise TypeError("Use better_garch.v07.Stratified with its default method")
    return price6(engine, day, series, strikes, model=model, side=side, root=root, mode=mode)


def verify():
    verify_previous()
    spec = json.loads((ROOT/"sobol7.json").read_bytes())
    if spec["version"] != __version__:
        raise ValueError("Unexpected version")
    for name, sha in spec["files"].items():
        if digest(ROOT.parent/name) != sha:
            raise ValueError("Changed input "+name)
    return spec


def dump(obj):
    print(json.dumps(obj, ensure_ascii=False, allow_nan=False), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["verify", "selftest", "price", "numerics", "benchmark",
                                      "stability", "report", "all"])
    p.add_argument("--backend", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--out", type=Path, default=Path("replay7"))
    p.add_argument("--workers", type=int)
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--refit", action="store_true", help="First verify the frozen 2024-25 common weights under v0.6")
    p.add_argument("--day", default="2026-01-02")
    p.add_argument("--series", default="202601F2")
    p.add_argument("--strikes", type=float, nargs="+", default=[27550.])
    p.add_argument("--model", choices=BASE, default="TwoSpeed")
    p.add_argument("--side", choices=["put","call"], default="put")
    p.add_argument("--mode", choices=["raw","common","legacy","smoother"], default="common")
    a = p.parse_args(argv)
    if a.workers is not None and a.workers < 1:
        p.error("workers must be positive")
    if a.refit and a.action not in ("all", "benchmark"):
        p.error("--refit is only for all and benchmark")
    spec = verify()
    if a.action == "verify":
        print("Verified 0.5 and 0.6 locks and", len(spec["files"]), "inputs for 0.7.0")
        return
    out, bk, quiet = a.out, a.backend, a.quiet
    workers = a.workers or (1 if bk=="cuda" else 5)
    if a.action == "price":
        with threadpool_limits(1), Stratified(bk) as e:
            y = price7(e, a.day, a.series, a.strikes, model=a.model, side=a.side, mode=a.mode)
            dump(dict(version=__version__, engine=e.name, day=a.day, series=a.series,
                      model=a.model, side=a.side, mode=a.mode, strikes=a.strikes, prices=y.tolist()))
        return
    if a.action == "stability" and not (out/"main"/"run.json").is_file():
        p.error("Run benchmark in this folder first")
    if out.resolve() == ROOT.resolve() or ROOT.resolve() in out.resolve().parents:
        p.error("Use an output directory outside the package")
    out.mkdir(parents=True, exist_ok=True)
    steps = ["selftest","numerics","benchmark","stability"] if a.action=="all" else [a.action]
    if a.refit:
        steps.insert(0, "refit")
    with threadpool_limits(1):
        for step in steps:
            start = perf_counter()
            if not quiet:
                print(f"Better-GARCH {__version__} | {step} | {bk} | {workers} workers", flush=True)
            if step == "refit":
                from .v06 import refit
                refit(out, bk, workers, quiet)
            elif step == "selftest":
                checks = validate(bk)
                save(out/"checks.json", checks)
                dump(checks)
            elif step == "numerics":
                dump(numerics(out/"numerics", bk, quiet))
            elif step in ("benchmark", "report"):
                for scope in ("main", "pilot"):
                    folder = out/scope
                    if step == "benchmark":
                        engine = panel(folder, bk, workers, quiet, pilot=scope=="pilot")
                        record(folder, engine, scope)
                    dump({scope:analyze(folder, scope)})
                if step=="report" and (out/"stability"/"run.json").is_file():
                    dump({"stability":stability(out)})
            elif step == "stability":
                folder = out/"stability"
                engine = additional_seeds(folder, bk, workers, quiet)
                record(folder, engine, step)
                dump({"stability":stability(out)})
            if not quiet:
                print(f"{step} completed in {perf_counter()-start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
