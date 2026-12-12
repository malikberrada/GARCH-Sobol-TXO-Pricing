"""Run the installed 0.5.0 wheel in legacy mode, audit its prices, and compare them with the published CPU run."""
import argparse
import csv
import gzip
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

from audit_v4 import audit
from comparison_v4 import write_table

BASE = Path(__file__).resolve().parents[1]
REFERENCE = BASE / "results_v4"
STAGES = ("prior", "local", "common", "smile")
MODELS = ("TwoSpeed", "HN", "HT", "Legacy03", "OneSpeed", "Collapsed")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prices(path):
    with gzip.open(path, "rt", encoding="utf8", newline="") as src:
        return {(r["date"], r["series"], r["strike"]): r for r in csv.DictReader(src)}


def check_run(folder, precision):
    expected = REFERENCE / precision
    checked = audit(folder, BASE / "results_v3", strict_legacy=False)
    result = json.loads((folder / "summary.json").read_text(encoding="utf8"))
    baseline = json.loads((expected / "summary.json").read_text(encoding="utf8"))
    if checked["precision"] != precision or checked["unique_quotes"] != 6826:
        raise ValueError("Incomplete TXO evaluation or wrong precision")
    if result["cohorts"].keys() != baseline["cohorts"].keys():
        raise ValueError("Unexpected comparison panels")
    filenames = ["summary.json"]
    max_price_delta = 0.
    max_rmse_delta = 0.
    for sample, original in baseline["cohorts"].items():
        reference_rmse = original["segments"]["all"]["rmse"]
        actual_rmse = result["cohorts"][sample]["segments"]["all"]["rmse"]
        max_rmse_delta = max(max_rmse_delta, max(abs(actual_rmse[k]-v) for k,v in reference_rmse.items()))
        name = sample + ".csv.gz"
        if not (expected / name).exists():
            continue  # Aggregates use the same seven quote files.
        filenames.append(name)
        current = prices(folder / name)
        reference = prices(expected / name)
        if current.keys() != reference.keys():
            raise ValueError(f"Quote identities differ in {name}")
        for key, values in current.items():
            prev = reference[key]
            if any(prev[k] != values[k] for k in ("bid", "ask", "steps", "expiry", "asof")):
                raise ValueError(f"Market data differ for {key}")
            max_price_delta = max(max_price_delta, max(
                abs(float(values[col])-float(prev[col])) for col in reference_rmse))
    same_files = {name:digest(folder/name)==digest(expected/name) for name in filenames}
    print(f"\n{precision} | {checked['unique_quotes']} quotes | {result['backend']}")
    print("regular_combined     " + "".join(f"{name:>12}" for name in MODELS))
    for stage in STAGES:
        scores = result["cohorts"]["regular_combined"]["segments"]["all"]["rmse"]
        print(f"{stage:<21}" + "".join(f"{scores[name+'_'+stage]:12.6f}" for name in MODELS))
    print(f"Maximum absolute price deviation from CPU: {max_price_delta:.10g} points")
    print(f"Maximum absolute panel RMSE deviation: {max_rmse_delta:.10g} points")
    print(f"Byte-identical reference files: {sum(same_files.values())}/{len(filenames)}")
    return {"audit": checked, "byte_identical": same_files,
            "max_abs_price_delta":max_price_delta, "max_abs_panel_rmse_delta":max_rmse_delta}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("cpu","cuda","auto"), default="cpu")
    parser.add_argument("--workers", type=int, choices=range(1,6))
    parser.add_argument("--precision", choices=("high","reference","both"), default="high")
    parser.add_argument("--out", type=Path, default=Path("reproduction"))
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--refit", action="store_true", help="Refit the 0.4 components once before pricing")
    action.add_argument("--check-only", action="store_true", help="Audit a previous complete run")
    parser.add_argument("--exact", action="store_true", help="Require byte-identical reference outputs")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(REFERENCE) or out==BASE:
        parser.error("Use an output directory separate from the published results.")
    out.mkdir(parents=True, exist_ok=True)
    workers = args.workers or (5 if args.backend=="cpu" else 1)
    precisions = ("high","reference") if args.precision=="both" else (args.precision,)
    common = ["--backend", args.backend, "--workers", str(workers)]
    cli = [sys.executable, "-m", "better_garch"]
    report = {}
    identical = True
    if not args.check_only:
        if version("better-garch") != "0.5.0":
            parser.error("Install the newly built Better-GARCH 0.5.0 wheel in legacy mode in this environment.")
        subprocess.run([*cli, "selftest", "--backend", args.backend], check=True)
    if args.refit:
        path = out / "fit" / "frozen_v4.json"
        subprocess.run([*cli, "fit", *common, "--out", str(path.parent)], check=True)
        same = digest(path)==digest(BASE/"src"/"better_garch"/"data"/"frozen_v4.json")
        report["refit_byte_identical"] = same
        identical = identical and same
        common.extend(["--params", str(path)])
        print(f"Refitted parameters byte-identical: {same}", flush=True)
    for i, precision in enumerate(precisions,1):
        print(f"[{i}/{len(precisions)}] {precision} | {out/precision}", flush=True)
        if not args.check_only:
            subprocess.run([*cli, "benchmark", *common, "--precision", precision,
                            "--out", str(out/precision)], check=True)
        report[precision] = check_run(out/precision, precision)
        identical = identical and all(report[precision]["byte_identical"].values())
    write_table(out, precisions)
    if len(precisions)==2:
        match = digest(out/"comparaison.csv")==digest(REFERENCE/"comparaison.csv")
        report["comparison_byte_identical"] = match
        identical = identical and match
        print(f"Comparison table byte-identical: {match}")
    (out/"verification.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print("Results", out)
    if args.exact and not identical:
        raise SystemExit("Exact CPU reproduction failed. See verification.json for differences.")


if __name__=="__main__":
    main()
