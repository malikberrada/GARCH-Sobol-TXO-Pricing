"""Recompute paired scores and exact legacy-mode preservation directly from the exported CSVs."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np


def read(path):
    with gzip.open(path,"rt") as f:return list(csv.DictReader(f))


def audit(out,legacy):
    meta=json.loads((out/"summary.json").read_text())
    report={"precision":meta["precision"],"cohorts":{}}
    for name,info in meta["cohorts"].items():
        rows=read(out/(name+".csv.gz"))
        target=(np.array([float(r["bid"]) for r in rows])+np.array([float(r["ask"]) for r in rows]))/2
        keys=[(r["date"],r["series"],int(r["strike"])) for r in rows]
        if len(set(keys))!=len(rows):raise ValueError("Duplicate contract date")
        if any(int.from_bytes(hashlib.sha256(("better-garch-txo-v1|"+str(k)).encode()).digest()[:4],"big")%4 for _,_,k in keys):
            raise ValueError("Strike outside permanent holdout")
        saved=info["segments"]["All"]["rmse"]
        for col,expected in saved.items():
            obs=np.asarray([float(r[col]) for r in rows])
            np.testing.assert_allclose(np.mean((obs-target)**2)**.5,expected,rtol=3.e-13)
        report["cohorts"][name]={"quotes":len(rows),"sessions":len(set(d for d,s,k in keys)),"unique_keys":True,"all_scores_checked":True}
        if name=="replay":
            old=read(legacy/("predictions_8192.csv.gz" if meta["precision"]=="high" else "predictions.csv.gz"))
            oldkeys=[(r["date"],r["series"],int(r["strike"])) for r in old]
            if keys!=oldkeys:raise ValueError("Original 0.2 replay population changed")
            delta=0.
            for prior,new in (("HN","HN"),("HT","HT"),("Better_v2","Better")):
                for a,b in (("prior","prior"),("local","local"),("smile","smile_v02")):
                    dif=[abs(float(r[new+"_"+b])-float(o[prior+"_"+a])) for r,o in zip(rows,old)]
                    delta=max(delta,max(dif))
            report["replay_max_deviation_from_legacy_points"]=delta
            if delta>1.e-7:raise ValueError(f"Difference from archived reference: {delta}")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--legacy",type=Path,default=Path("results_v2"))
    args=p.parse_args()
    print(json.dumps(audit(args.directory,args.legacy),indent=2))
