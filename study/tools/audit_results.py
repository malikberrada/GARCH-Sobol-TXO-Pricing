"""Independent split, error, one-step smile and conditional integration audit."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from better_garch.engine import Engine
from better_garch.acquire import reserved
from better_garch.study import DATA, block_intervals

def audit(folder):
    folder=Path(folder)
    res=json.loads((folder/"summary.json").read_text())
    with gzip.open(folder/"predictions.csv.gz","rt") as stream:
        rows=list(csv.DictReader(stream))
    with gzip.open(DATA/"quotes.csv.gz","rt") as stream:
        source={(r["date"],r["series"],int(r["strike"])):r for r in csv.DictReader(stream) if r["date"].startswith("2025") and r["reserved"]=="1"}
    labels=["HN","HT","TwoSpeed","Mixture","Better"]
    keys=[(r["date"],r["series"],int(r["strike"])) for r in rows]
    assert len(set(keys))==len(rows) and set(keys)==set(source)
    for k,r in zip(keys,rows):
        assert reserved(k[2])
        ref=source[k]
        for name in ("bid","ask","forward","steps"):
            assert float(r[name])==float(ref[name])
    dates=np.array([key[0] for key in keys])
    scores=np.array([[float(r[x])-(float(r["bid"])+float(r["ask"]))/2 for x in labels] for r in rows])
    for i,k in enumerate(labels):
        np.testing.assert_allclose(np.sqrt(np.mean(scores[:,i]**2)),res["segments"]["All"]["rmse"][k],rtol=1e-12)
    ci=block_intervals(dates,scores[:,[0,1,3]],2000,True)
    groups=defaultdict(list)
    for r,k in zip(rows,keys):
        if r["steps"]=="1": groups[k[:2]].append((r,source[k]))
    gaps=[]
    with Engine("cpu") as e:
        for group,items in sorted(groups.items()):
            if len(items)<2: continue
            k=np.array([float(r["strike"])/float(r["forward"]) for r,_ in items])
            def bounds(field):
                prices=np.array([float(r[field])/(float(r["forward"])*float(ref["discount"])) for r,ref in items])
                return e.implied_sd(k,prices)
            gaps.append(float(np.max(bounds("bid"))-np.min(bounds("ask"))))
    return {"heldout_rows_verified":len(rows),"unique_reserved_strikes":len(set(k[2] for k in keys)),
            "one_step_books_with_at_least_two_reserved_strikes":len(gaps),
            "one_step_books_with_disjoint_flat_IV_intersection":sum(x>1e-9 for x in gaps),
            "mixture_paired_gain_CI95_pct":dict(zip(labels[:2],ci))}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("result_dir",type=Path)
    args=p.parse_args()
    value=audit(args.result_dir)
    print(json.dumps(value,indent=2))
    (args.result_dir/"audit.json").write_text(json.dumps(value,indent=2),encoding="utf-8")
