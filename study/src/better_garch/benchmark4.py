"""Frozen comparison of two physical rates, a collapsed control and one-speed benchmarks."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import multiprocessing
import os
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from .accuracy import frozen
from .acquire import write_csv
from .books import ROOT
from .cli import save
from .component_api import MODELS, MODES, mark_all, parameters_at, state_stream
from .components import VarianceComponents
from .engine import Engine
from .inference4 import BOOT, COLS, MARGIN, META, summarize, term_scores
from .market import Market
from .progress import Progress
from .selection import fingerprint
from .short_panel import COHORTS, panels
from .surface_api import PRECISION, load_surface

DATA_FILES = ("books.csv.gz","spot_v2.csv.gz","december_books.csv.gz","december_spot.csv.gz",
              "night.csv.gz","component_extra.csv.gz")
END = "2026-12-11"


def seal(config, root, out):
    base = Path(__file__).parent
    code = [p for p in base.glob("*.py") if p.stem not in ("command4","validation4","__init__","cli")]
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    record = {
        "frozen_sha256":fingerprint(config), "parent_parameters_sha256":config["parent_parameters_sha256"],
        "parent_smile_sha256":config["parent_smile_sha256"],
        "code_sha256":{p.name:digest(p) for p in sorted(code)},
        "data_sha256":{n:digest(Path(root)/n) for n in DATA_FILES},
        "native_sha256":{p.name:digest(p) for p in sorted((base/"bin").glob("*")) if p.is_file()},
        "primary":"regular_combined, high preset, held-out mid-price RMSE by mode, points",
        "working_margin_pct":MARGIN, "interval_rule":"lower gain bound > -1% vs Legacy03, per mode",
        "modes":MODES,"models":MODELS,"bootstrap":BOOT, "precision":PRECISION,
        "known":COHORTS[:3],"additional":COHORTS[3:],
        "additional_short":"deep_regular + night_gap + night_december, report each separately as well",
        "history":"The old December prior diagnostic influenced the level constraint. Additional samples overlap calendar dates.",
        "term":"98% of forward, interpolate total variance on hidden strikes within 0.015 on either side; longest minus shortest eligible tenor per date, annualize by 252 steps."}
    save(Path(out)/"pretest.json",record)
    return record


def _predict(engine, market, samples, config, num, name, quiet):
    parent, surface = frozen(), load_surface()
    spec = VarianceComponents(**config["chosen"])
    required = ("TwoSpeed","OneSpeed") if name in ("TwoSpeed","Collapsed") else (name,)
    history = {n:dict(state_stream(engine,market,n,spec,num,parent,quiet=quiet)) for n in required}
    groups = defaultdict(list)
    for label, entries in samples.items():
        for asof, c in entries:
            groups[asof,c.day,c.series].append((label,c))
    prefix = "" if os.environ.get("BETTER_GARCH_PROGRESS_LABEL") else name+" | "
    bar = Progress(prefix+"historical, closing and smile prices", len(groups), not quiet, "books")
    result = {}
    for i, ((asof, day, series), group) in enumerate(groups.items(),1):
        free = {n:parameters_at(engine,market,history[n],day,asof,n,num,parent) for n in required}
        strikes = np.concatenate([c.targets.strike for _,c in group])
        values = mark_all(engine,group[0][1],free,name,num,parent,surface,config,strikes)
        if name=="OneSpeed":
            labels = ["OneSpeed_"+mode for mode in MODES]+["Legacy03_"+mode for mode in MODES]
        elif name=="TwoSpeed":
            labels = ["TwoSpeed_"+mode for mode in MODES]+["TwoSpeed_raw_prior","TwoSpeed_raw_local"]
        else:
            labels = [name+"_"+mode for mode in MODES]
        if values.shape!=(len(labels),len(strikes)):
            raise ValueError("Unexpected number of model outputs")
        for k, vector in zip(strikes,values.T):
            key = day,series,asof,int(k)
            if key in result:
                raise ValueError("Duplicate test quote")
            result[key] = vector.tolist()
        bar.update(i,day)
    if not result:
        raise ValueError("No test quotes for "+name)
    return labels,result


def _worker(name, backend, root, cohorts, config, num, quiet):
    os.environ["BETTER_GARCH_PROGRESS_LABEL"] = name
    with Engine(backend) as engine, threadpool_limits(limits=1,user_api="blas"):
        market = Market(engine,root,end=END,quiet=True)
        samples = panels(engine,market,root,cohorts)
        return _predict(engine,market,samples,config,num,name,quiet)


def _evaluate(engine, root, cohorts, market, samples, config, num, workers, quiet):
    bar = Progress("Paired comparisons",len(MODELS),not quiet,"models")
    if workers==1:
        result = {}
        for i,name in enumerate(MODELS,1):
            result[name] = _predict(engine,market,samples,config,num,name,quiet)
            bar.update(i,name,force=True)
        return result
    backend = "cuda" if engine.gpu else "cpu"
    with ProcessPoolExecutor(max_workers=min(workers,len(MODELS)),
                             mp_context=multiprocessing.get_context("spawn")) as pool:
        jobs = {pool.submit(_worker,n,backend,root,cohorts,config,num,quiet):n for n in MODELS}
        result = {}
        for i,job in enumerate(as_completed(jobs),1):
            result[jobs[job]] = job.result()
            bar.update(i,jobs[job],force=True)
        return result


def run(engine, config, out, root=ROOT, precision="high", which="all", workers=1, quiet=False):
    root, out = Path(root), Path(out)
    out.mkdir(exist_ok=True,parents=True)
    seal(config,root,out)
    num = PRECISION[precision]
    use = COHORTS if which=="all" else [which]
    market = Market(engine,root,end=END,quiet=quiet)
    samples = panels(engine,market,root,use)
    predictions = _evaluate(engine,root,use,market,samples,config,num,workers,quiet)
    bundle = {"version":"0.4.0","precision":precision,"numerics":num,"backend":engine.name,
              "frozen_sha256":fingerprint(config),"unit":"TAIEX index points","cohorts":{}}
    tables = {}
    for label, entries in samples.items():
        rows = []
        for asof,c in entries:
            for i,k in enumerate(c.targets.strike):
                key = c.day,c.series,asof,int(k)
                values = {}
                for name in MODELS:
                    fields,data = predictions[name]
                    values.update(zip(fields,data[key]))
                rows.append([c.day,c.series,c.expiry,c.steps,int(k),c.forward,c.discount,
                             c.targets.bid[i],c.targets.ask[i],len(c.anchors),len(c.wide),asof,
                             *(values[col] for col in COLS)])
        write_csv(out/(label+".csv.gz"),[*META,*COLS],rows)
        tables[label] = rows
    if which=="all":
        tables["regular_combined"] = tables["regular_replay"]+tables["december_replay"]
        tables["additional_short"] = tables["deep_regular"]+tables["night_gap"]+tables["night_december"]
        bundle["term_unit"] = "annualized volatility percentage points"
        bundle["term"] = term_scores(engine,tables["regular_combined"]+tables["regular_6_10"],quiet)
    bar = Progress("Scores and paired confidence intervals",len(tables),not quiet,"panels")
    for i,(label,rows) in enumerate(tables.items(),1):
        stats = summarize(rows,quiet)
        bundle["cohorts"][label] = stats
        scores = stats["segments"]["all"]
        print(label, scores["quotes"],"TwoSpeed RMSE", " | ".join(
            f"{mode} {scores['rmse']['TwoSpeed_'+mode]:.6f}" for mode in MODES),flush=True)
        bar.update(i,label,force=True)
    save(out/"summary.json",bundle)
    return bundle
