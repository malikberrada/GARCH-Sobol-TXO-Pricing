"""Recalculate the primary estimates from archived prices with the Python standard library."""

import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, pvariance

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study"
EXP = STUDY / "jcf070"
SHA256 = "76515354fa12e772f80f870e96e284da3e31af03b2009c92987508bdfa61df6a"
PROTOCOL = "de373c1d379aef3aeb0f544e59ac3ca1d769b33974701d82135ad565a82bf3e9"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(a, b, tol=1e-9):
    if not math.isfinite(a) or not math.isclose(a, b, rel_tol=0, abs_tol=tol):
        raise ValueError(f"Mismatch: {a} vs {b}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_files():
    manifest = STUDY / "SHA256SUMS.json"
    require(digest(manifest) == SHA256, "Changed compact release manifest")
    require(digest(EXP / "protocol.json") == PROTOCOL, "Changed experiment design")
    if __package__:
        from .csv_inputs import install_inputs
    else:
        from csv_inputs import install_inputs
    install_inputs(json.loads(manifest.read_bytes()))
    count = 0
    for file in (manifest, ROOT / "docs" / "experiment-files.json"):
        for name, expected in json.loads(file.read_bytes()).items():
            path = STUDY / name
            require(path.is_file() and digest(path) == expected, f"Missing or changed file: {name}")
            count += 1
    print(f"Verified {count} study files, the compact release manifest and the protocol.")


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def rmse(errors):
    return math.sqrt(mean(e * e for e in errors))


def gain(a, b):
    return 100 * (1 - b / a)


def market(folder):
    data = rows(folder / "prices.csv.gz")
    keys = {(row["date"], row["series"], row["strike"]) for row in data}
    sessions = len({key[0] for key in keys})
    require(len(data) == len(keys) == 3377 and sessions == 207, "TXO sample changed")
    require(len({key[:2] for key in keys}) == 305, "Unexpected date-expiry count")
    mid = [(float(row["bid"]) + float(row["ask"])) / 2 for row in data]
    values = []
    for version in ("v06", "v07"):
        prices = [float(row[version + "_common_TwoSpeed"]) for row in data]
        values.append(rmse(y - x for y, x in zip(prices, mid, strict=True)))
    reference = next(r for r in rows(folder / "by_step.csv") if r["mode"] == "common" and r["steps"] == "all")
    for value, key in zip(values, ("rmse_v06", "rmse_v07"), strict=True):
        close(value, float(reference[key]))
    delta = gain(*values)
    close(delta, float(reference["gain_pct"]))
    print(f"TXO, {len(data):,} puts over {sessions} dates, common smile"
          f" | {values[0]:.6f} -> {values[1]:.6f} | RMSE reduction {delta:+.4f}%")


def covariance(x, y):
    mx, my = mean(x), mean(y)
    return mean((a - mx) * (b - my) for a, b in zip(x, y, strict=True))


def numerical(raw, ref):
    plan = json.loads((EXP / "protocol.json").read_bytes())
    cases = [c[0] for c in plan["cases"]]
    strikes = plan["strikes_over_forward"]
    seeds = plan["test_seeds"]
    horizons = plan["primary_steps"]
    targets = {(int(r["steps"]), r["case"], float(r["k"])): float(r["primary"])
               for r in rows(ref / "targets.csv")}
    estimates = {}
    for filename, field in (("prices.csv", "method"), ("halves.csv", "part")):
        for row in rows(raw / filename):
            if row["paths"] != "16384" or int(row["steps"]) not in horizons:
                continue
            key = int(row["steps"]), row["case"], int(row["seed"]), row[field]
            require(key not in estimates, f"Duplicate {key}")
            estimates[key] = [float(row[f"k{i+1}"]) for i in range(len(strikes))]
    errors = {m: [] for m in plan["methods"][:2]}
    parts, gaps = [], []
    for t in horizons:
        for state in cases:
            for i, strike in enumerate(strikes):
                def sample(label):
                    return [estimates[t, state, s, label][i] for s in seeds]

                x, y, r = map(sample, ("X", "Y", "R"))
                a, b = map(sample, errors)
                for key, measured, other in zip(errors, (a, b), (r, y), strict=True):
                    for v, one, two in zip(measured, x, other, strict=True):
                        close(v, (one + two) / 2, 1e-7)
                        errors[key].append(v - targets[t, state, strike])
                parts.append((covariance(x, r) - covariance(x, y)) / 2)
                gaps.append(pvariance(a) - pvariance(b))
                close(gaps[-1], parts[-1] + (pvariance(r) - pvariance(y)) / 4)
    require((len(parts), len(seeds)) == (96, 24), "Unexpected panel size")
    expected = json.loads((ref / "key.json").read_bytes())["at_16384"]
    old, new = (rmse(e) for e in errors.values())
    close(old, expected["rmse_stratified_anti"])
    close(new, expected["rmse_stratified"])
    close(gain(old, new), expected["gain_pct"])
    variance = next(r for r in rows(ref / "mechanism.csv") if r["steps"] == "core")
    close(mean(parts), float(variance["covariance_part"]))
    close(mean(gaps), float(variance["variance_delta"]))
    print(f"Synthetic, {len(parts)} prices x {len(seeds)} scrambles at 16,384 paths"
          f" | {old:.6f} -> {new:.6f} | RMSE reduction {gain(old, new):+.2f}%")
    print(f"Covariance term / variance gap | {mean(parts):.9f} / {mean(gaps):.9f}"
          f" = {100 * mean(parts) / mean(gaps):.2f}%")


def audit():
    check_files()
    numerical(EXP / "mesures_cpu", EXP / "reference")
    market(STUDY / "results_v7" / "main")


if __name__ == "__main__":
    audit()
