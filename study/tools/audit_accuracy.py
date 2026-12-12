"""Independent CSV-level verification of the permanent strike holdout and reported scores."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np


def audit(root):
    with gzip.open(root/"predictions.csv.gz","rt") as f:
        rows=list(csv.DictReader(f))
    meta=json.loads((root/"summary.json").read_text())
    fields=list(rows[0]);names=fields[fields.index("bracketed")+1:]
    dates=[r["date"] for r in rows]
    keys={(r["date"],r["series"],int(r["strike"])) for r in rows}
    assert len(keys)==len(rows)
    for r in rows:
        k=int(r["strike"])
        code=hashlib.sha256(("better-garch-txo-v1|"+str(k)).encode("ascii")).digest()
        assert int.from_bytes(code[:4],"big")%4==0
        assert "2026-01-01"<=r["date"]<"2026-12-01" and .93<=k/float(r["forward"])<1
        assert 1<=int(r["steps"])<=5 and float(r["bid"])>0 and float(r["ask"])>=float(r["bid"])
    seg=meta["segments"]["All"]
    assert len(rows)==seg["n"] and len(set(dates))==seg["sessions"]
    b=np.array([float(r["bid"]) for r in rows]);a=np.array([float(r["ask"]) for r in rows])
    for name in names:
        p=np.array([float(r[name]) for r in rows])
        err=p-(a+b)/2
        assert np.isfinite(p).all()
        own=[np.sqrt(np.mean(err**2)),np.mean(abs(err)),100*np.mean((p>=b)&(p<=a))]
        reported=[seg["metrics"][x][name] for x in ("rmse","mae","inside_pct")]
        np.testing.assert_allclose(own,reported,rtol=4.e-13)
    return {"rows":len(rows),"sessions":len(set(dates)),"unique_strikes":len(set(r["strike"] for r in rows)),
            "methods":len(names),"all_permanent_holdouts":True,"metrics_verified":True,
            "predictions_sha256":hashlib.sha256((root/"predictions.csv.gz").read_bytes()).hexdigest()}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    opt=p.parse_args()
    print(json.dumps(audit(opt.directory),indent=2))
