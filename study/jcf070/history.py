"""Recreate the two retrospective series from the archived price-by-seed panel."""
import csv
import gzip
from pathlib import Path
import numpy as np

from plan import PAIR, FULL, require, write_csv

HORIZONS = (2,3,5)
GROUPS = dict(original=[107,277,1373,2003,3541,6421,9377,14009,21433,31873,42641,54059],
              additional=list(range(90001,90013)))
KS = ["0.93","0.95","0.97","0.98","0.99","1.0"]
REGIMES = ("normal","stress")


def unique(path, keys, choose=lambda r: True):
    data = {}
    with (gzip.open if path.suffix==".gz" else open)(path,"rt",encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            if choose(row):
                key = tuple(row[v] for v in keys)
                require(key not in data, f"Doublon dans {path.name} : {key}")
                data[key] = row
    return data


def lookup(path):
    def picked(r):
        return int(r["paths"])==16384 and r["method"] in (PAIR,FULL)
    p = unique(path/"prices.csv.gz", ("group","method","case","steps","seed"), picked)
    refs = unique(path/"reference.csv",("case","steps","k"))
    r = unique(path/"scenarios.csv",("group","method","case","steps"),picked)
    total = unique(path/"metrics.csv",("group","method"),picked)
    require([len(a) for a in (p,refs,r,total)] == [288,36,24,4],
            "Couverture historique incorrecte, vérifier le dossier numerics.")
    output=[]
    for group,seeds in GROUPS.items():
        err = {}
        for method in [PAIR,FULL]:
            for t in HORIZONS:
                chunks = []
                for case in REGIMES:
                    target = np.array([float(refs[case,str(t),k]["mean"]) for k in KS])
                    v = np.array([[float(p[group,method,case,str(t),str(s)][k]) for k in KS] for s in seeds])
                    squared = (v-target)**2
                    expected = float(r[group,method,case,str(t)]["rmse"])
                    require(np.isfinite(squared).all() and abs(np.sqrt(squared.mean())-expected)<1e-8,
                            f"RMSE historique incohérente {group} {case} {t} {method}")
                    chunks.append(squared.ravel())
                err[method,t] = np.concatenate(chunks)
            err[method,"all"] = np.concatenate([err[method,t] for t in HORIZONS])
            require(abs(np.sqrt(err[method,"all"].mean())-float(total[group,method]["rmse"]))<1e-8,
                    "RMSE globale incohérente")
        for t in (*HORIZONS,"all"):
            a,b = (float(np.sqrt(err[m,t].mean())) for m in (PAIR,FULL))
            require(a>0, "RMSE de contrôle nulle")
            output.append(dict(group=group,steps=t,paths=16384,observations=len(err[PAIR,t]),
                               rmse_v06=a,rmse_v07=b,gain_pct=100*(1-b/a)))
    return output


def pct(x):
    return f"{x:+.2f} %".replace(".",",").replace("-","−")


def table(rows):
    by_key = {(r["group"],r["steps"]):r["gain_pct"] for r in rows}
    lines = ["## Réduction de la RMSE numérique à 16 384 trajectoires","",
             "| Échéance | Série initiale | Série supplémentaire |","|---|---:|---:|"]
    for t in (*HORIZONS,"all"):
        label = f"{t} séances" if t!="all" else "**Ensemble**"
        a,b = [pct(by_key[g,t]) for g in GROUPS]
        if t=="all":
            a,b = f"**{a}**",f"**{b}**"
        lines.append(f"| {label} | {a} | {b} |")
    lines += ["","À trois et cinq séances, le réseau complet réduit la RMSE dans les deux séries. "
              "À deux séances, le signe du gain varie. Les deux séries ont servi au développement.",
              "", "Chaque ligne par échéance agrège 2 états × 6 strikes × 12 brouillages. "
              "La ligne d’ensemble utilise les 432 erreurs de chaque série. "
              "Le gain vaut 100 × (1 − RMSE de la 0.7 / RMSE de la 0.6). La référence historique est simulée.",""]
    return "\n".join(lines)


def historical(source,dest=None,standalone=False):
    source = Path(source)
    rows = lookup(source if source.name=="numerics" else source/"numerics")
    if dest is not None:
        if standalone:
            dest.mkdir(parents=True, exist_ok=False)
        write_csv(dest/"horizons.csv",rows)
        (dest/"horizons.md").write_text(table(rows),encoding="utf-8",newline="\n")
    if standalone:
        for r in rows:
            print(r["group"],r["steps"],format(r["gain_pct"],"+.4f"),"%")
    return rows
