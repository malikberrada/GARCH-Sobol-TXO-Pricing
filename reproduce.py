"""Run the reproducibility checks from the repository root."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from scripts.audit import STUDY, EXP, ROOT, audit, market, numerical
from scripts.build_cpu import build


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", default="audit",
                        choices=["audit", "check", "numerical", "market", "all"],
                        help="audit archived prices, check code and reports, or recompute experiments")
    parser.add_argument("--workers", type=int, default=4, help="processes used for TXO pricing")
    parser.add_argument("--out", type=Path, help="fresh output directory for a replay")
    parser.add_argument("--refit", action="store_true", help="also refit historical TXO smoother weights")
    parser.add_argument("--timing", action="store_true", help="also repeat the machine-dependent timing study")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    if args.refit and args.task not in ("market", "all"):
        parser.error("--refit requires market or all")
    if args.timing and args.task not in ("numerical", "all"):
        parser.error("--timing requires numerical or all")
    if args.out and args.task in ("audit", "check"):
        parser.error("--out is for a simulation replay")
    return args


def check(run, tmp):
    run("-m", "unittest", "discover", "-s", "tests", "-v")
    run("-m", "unittest", "discover", "-s", "jcf070", "-v")
    run("jcf070/run.py", "verify", "--out", EXP / "mesures_cpu", "--dest", EXP / "reference")
    # Re-estimate paired confidence intervals from stored market prices, offline.
    reports = tmp / "reports"
    for name, part in (("main", "prices"), ("pilot", "prices"), ("stability", "seeds")):
        dest = reports / name
        dest.mkdir(parents=True)
        for file in ("run.json", part + ".csv.gz"):
            shutil.copyfile(STUDY / "results_v7" / name / file, dest / file)
    run("-m", "better_garch.v07", "report", "--out", reports)
    run("tools/compare_v7.py", reports, "--scope", "benchmark")
    run("-m", "better_garch.v07", "price", "--backend", "cpu", "--strikes", "27550")


def replay(args, run):
    base = args.out or ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S")
    base = base.resolve()
    if base.is_relative_to(STUDY) or base.exists():
        raise SystemExit("Choose a new output directory outside study/ with --out.")
    base.mkdir(parents=True)
    print("Writing results to", base, flush=True)
    historical = STUDY / "results_v7"
    if args.task in ("market", "all"):
        output = base / "v07"
        complete = args.task == "all"
        run("-m", "better_garch.v07", "all" if complete else "benchmark",
            "--backend", "cpu", "--workers", args.workers, "--out", output,
            *(["--refit"] if args.refit else []))
        run("tools/compare_v7.py", output, "--scope", "all" if complete else "benchmark")
        market(output / "main")
        if complete:
            historical = output
    if args.task in ("numerical", "all"):
        output = base / "sobol"
        common = ["--out", output, "--source", historical]
        run("jcf070/run.py", "all" if args.timing else "fixed", "--backend", "cpu", *common)
        run("jcf070/run.py", "verify", *common)
        numerical(output, output / "report")
    print("Results:", base)


def main():
    args = arguments()
    audit()
    if args.task == "audit":
        print("PASS | archived prices")
        return
    with TemporaryDirectory(prefix="garch-replay-") as directory:
        tmp = Path(directory)
        package = tmp / "installed"
        build(package)
        env = dict(os.environ, PYTHONPATH=str(package), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                   OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")

        def run(*parts):
            print("\n>", "python", *parts, flush=True)
            subprocess.run([sys.executable, *map(str, parts)], env=env, cwd=STUDY, check=True)

        run("tools/verify_freeze.py")
        run("jcf070/run.py", "preflight", "--backend", "cpu")
        if args.task in ("check", "all"):
            check(run, tmp)
        if args.task != "check":
            replay(args, run)
    print(f"PASS | {args.task}")


if __name__ == "__main__":
    main()
