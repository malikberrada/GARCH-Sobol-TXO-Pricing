"""Independent audit of price rows, chronological keys, reported losses and 0.3 replay."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

REPLAY = {"regular_replay":"replay","december_replay":"new_regular","night_replay":"new_after_hours"}
MODES = ("prior","local","common","smile")


def read(path):
    with gzip.open(path,"rt",encoding="utf8") as src:
        return list(csv.DictReader(src))


def key(r):
    return r["date"],r["series"],int(r["strike"])


def audit(directory, legacy, *, strict_legacy=True):
    summary = json.loads((directory/"summary.json").read_text(encoding="utf8"))
    output = {"precision":summary["precision"],"panels":{}}
    known = set()
    panels = {}
    for label, information in summary["cohorts"].items():
        if label=="regular_combined":
            rows = panels["regular_replay"]+panels["december_replay"]
        elif label=="additional_short":
            rows = panels["deep_regular"]+panels["night_gap"]+panels["night_december"]
        else:
            rows = read(directory/(label+".csv.gz"))
            night = label.startswith("night")
            for row in rows:
                d,s,k = key(row)
                signature = (night,d,s,k)
                if signature in known:
                    raise ValueError("Quote counted twice across samples")
                known.add(signature)
                first = hashlib.sha256(f"better-garch-txo-v1|{k}".encode("ascii")).digest()[:4]
                if int.from_bytes(first,"big")%4:
                    raise ValueError("Unmasked strike in evaluation")
                if (night and row["asof"]>=d) or (not night and row["asof"]!=d):
                    raise ValueError("As-of mismatch")
                b,a = float(row["bid"]),float(row["ask"])
                kf = k/float(row["forward"])
                valid_range = .88<=kf<.93 if label=="deep_regular" else .93<=kf<1
                if not (valid_range and 0<b<=a<float(row["discount"])*k and a-b<=max(2.,.175*(a+b))):
                    raise ValueError("Quote outside registration filters")
                if not ((6<=int(row["steps"])<=10) if label=="regular_6_10" else (1<=int(row["steps"])<=5)):
                    raise ValueError("Invalid maturity")
        panels[label] = rows
        metrics = information["segments"]["all"]
        if len(rows)!=metrics["quotes"] or len({r["date"] for r in rows})!=metrics["dates"]:
            raise ValueError("Inconsistent date or quote count")
        target = np.array([.5*(float(r["bid"])+float(r["ask"])) for r in rows])
        for field,value in metrics["rmse"].items():
            err = np.array([float(r[field]) for r in rows])-target
            actual = np.sqrt(err@err/len(rows))
            np.testing.assert_allclose(actual,value,rtol=1e-12)
            np.testing.assert_allclose(np.mean(abs(err)),metrics["mae"][field],rtol=1e-12)
        match = {"quotes":len(rows),"dates":metrics["dates"],"columns":len(metrics["rmse"])}
        if label in REPLAY:
            old = {key(r):r for r in read(legacy/summary["precision"]/(REPLAY[label]+".csv.gz"))}
            if set(old)!={key(r) for r in rows}:
                raise ValueError("Market population differs from 0.3")
            err = 0.
            for row in rows:
                archived = old[key(row)]
                if any(archived[k]!=row[k] for k in ("bid","ask","forward","discount","steps","expiry")):
                    raise ValueError("Market inputs differ from published 0.3 table")
                for mode in MODES:
                    err = max(err,abs(float(archived["Better_"+mode])-float(row["Legacy03_"+mode])))
            if strict_legacy and err>1.e-7:
                raise ValueError(f"Legacy price difference {err}")
            match["max_legacy_abs_error"] = err
        output["panels"][label] = match
    output["unique_quotes"] = len(known)
    for label, data in summary.get("term",{}).items():
        if data["dates"]:
            values = np.array([r[5:] for r in data["spreads"]])
            err = values[:,1:]-values[:,:1]
            np.testing.assert_allclose(np.mean(err**2,axis=0)**.5,
                                       [data["rmse"][c] for c in data["columns"][6:]],rtol=1.e-12)
    return output


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--legacy",type=Path,default=Path(__file__).resolve().parents[1]/"results_v3")
    args = p.parse_args()
    print(json.dumps(audit(args.directory,args.legacy),indent=2))
