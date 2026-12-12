"""Verify the numerical study, paired panels, seeds, controls and bootstrap results."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT/"results_v7"


def records(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


def check_file(name, path, atol):
    expected = records(REF/name)
    tested = records(path/name)
    if not expected or len(tested)!=len(expected) or list(tested[0])!=list(expected[0]):
        raise ValueError(f"{name} has different coverage or columns")
    worst = 0.
    for i, (x, y) in enumerate(zip(tested, expected), 2):
        for k, ref in y.items():
            v = x[k]
            if k in ("series", "date", "method", "case", "strike", "seed", "paths", "block", "steps",
                     "quotes", "dates", "model", "mode", "group", "control", "n", "positive", "mask"):
                if v!=ref:
                    raise ValueError(f"{name} row {i} {k} differs")
                continue
            try:
                a, b = float(v), float(ref)
            except (ValueError, TypeError):
                if v!=ref:
                    raise ValueError(f"{name} row {i} changed label {k}")
                continue
            if not math.isfinite(a) or not math.isfinite(b) or abs(a-b)>atol:
                raise ValueError(f"{name} row {i} {k}: {v} vs {ref}, tolerance {atol}")
            worst = max(worst, abs(a-b))
    print(f"OK {name} | n={len(tested)} | max abs diff {worst:.9g}")


def check_archive(run, scope, atol):
    # Match the complete 0.6 release by label rather than relying on its row order.
    archive = records(ROOT/"results_v6"/scope/"predictions.csv.gz")
    old_control = records(ROOT/"results_v6/ablation/reserve/paired.csv.gz") if scope=="main" else []
    names = ["HN", "HT", "OneSpeed", "TwoSpeed", "Collapsed"]
    def key(r):
        return tuple(r[k] for k in ("date","series","steps","strike","bid","ask","forward","discount"))
    def extract(rows, models):
        return {key(r):[float(r[f"{p}_{m}"]) for p in ("raw","common") for m in models] for r in rows}
    old = extract(archive, names)
    after = extract(old_control, ["AfterFit"])
    rows = records(run/scope/"prices.csv.gz")
    if len(old)!=len(rows) or set(old)!=set(map(key,rows)) or (scope=="main" and set(after)!=set(old)):
        raise ValueError("Mismatched 0.6 observations")
    largest = 0.
    for r in rows:
        x = [float(r[f"v06_{p}_{m}"]) for p in ("raw","common") for m in names]
        y = old[key(r)]
        if after:
            x += [float(r["v06_raw_AfterFit"]), float(r["v06_common_AfterFit"])]
            y = y+after[key(r)]
        largest = max(largest, float(np.max(np.abs(np.subtract(x,y)))))
    if largest > atol:
        raise ValueError(f"v0.6 {scope} drift {largest}")
    print(f"OK v0.6 {scope} | n={len(rows)} | max abs diff {largest:.9g}")


def compare(run, scope="all", atol=1e-6):
    if not 0 <= atol < float("inf"):
        raise ValueError("Invalid tolerance")
    if run.resolve()==REF.resolve():
        raise ValueError("Use a separate reproduction folder")
    if scope in ("numerics","all"):
        for item in ("metrics.csv","scenarios.csv","reference.csv","prices.csv.gz"):
            check_file("numerics/"+item, run, atol)
        if scope=="all" or (run/"checks.json").exists():
            checks = json.loads((run/"checks.json").read_bytes())
            for k, ref in json.loads((REF/"checks.json").read_bytes()).items():
                if k=="gpu_vs_cpu":
                    if checks[k] is not None and not 0<=checks[k]<=1e-10:
                        raise ValueError("CPU/GPU divergence")
                elif not math.isclose(checks[k],ref,rel_tol=0,abs_tol=atol):
                    raise ValueError("Self-test drift "+k)
    if scope in ("benchmark","all"):
        for part in ("main","pilot"):
            for item in ("prices.csv.gz","metrics.csv","by_step.csv"):
                check_file(part+"/"+item,run,atol)
            check_archive(run,part,atol)
            for v in ("v06","v07"):
                files = ["rmse.csv","transition.csv","paired.csv.gz"]
                if part == "main":
                    files += ["intervals.csv","delete_date.csv"]
                for item in files:
                    check_file(part+"/"+v+"/"+item, run, atol)
                name = part+"/"+v+"/decision.json"
                if json.loads((REF/name).read_bytes())!=json.loads((run/name).read_bytes()):
                    raise ValueError("Decision changed: "+name)
        check_file("main/vs_v06.csv",run,atol)
    if scope=="all":
        for item in ("seeds.csv.gz","metrics.csv","vs_v06.csv"):
            check_file("stability/"+item,run,atol)
    if (run/"refit_check.json").exists():
        cfg=json.loads((run/"refit_check.json").read_bytes())
        if cfg["counts"]!=[2458,7996] or not cfg["identical_catalog"] or not 0<=cfg["max_abs_difference"]<=1e-5:
            raise ValueError("Refit verification failed")
    print("PASS |",scope,"| absolute tolerance",atol,"| elapsed times excluded")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("--scope",choices=["all","numerics","benchmark"],default="all")
    p.add_argument("--atol",type=float,default=1.e-6)
    arg=p.parse_args()
    compare(arg.run,arg.scope,arg.atol)
