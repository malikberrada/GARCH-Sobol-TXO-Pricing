"""Public CLI for the one-speed optimization."""
import argparse
import hashlib
import json
from pathlib import Path

from .accuracy import evaluate, frozen, price_at_close, report
from .books import ROOT, build_books
from .cli import save
from .engine import Engine
from .market import Market
from .selection import fingerprint, freeze

HIGH={"eval_paths":8192,"state_paths":512,"fit_paths":512,"surface_paths":2048,"seed":7841}

DISPLAY={"Better":"Mixture2","Better-v1":"Mixture1","HN":"HN","HT":"HT","Quotes":"Quotes"}


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal(chosen,root,out):
    inputs=json.loads((root/"book_sources.json").read_text())["sha256"]
    if inputs!=chosen["data_sha256"]:
        raise ValueError("The registered parameters and data snapshot disagree")
    base=Path(__file__).parent
    files=("acquire.py","books.py","market.py","study.py","engine.py","temporal.py",
           "snapshot.py","selection.py","accuracy.py","command.py")
    save(out/"pretest.json",{"parameters_sha256":fingerprint(chosen),"data_sha256":inputs,
         "prior_calibration_sha256":_hash(ROOT/"frozen.json"),
         "code_sha256":{f:_hash(base/f) for f in files},
         "protocol":chosen["protocol"]})


def main():
    p=argparse.ArgumentParser(prog="better-garch",description="Single-speed GARCH pricing of TAIEX puts on unseen strikes.")
    subs=p.add_subparsers(dest="cmd",required=True)
    for name,aliases,doc in (
        ("benchmark",["accuracy"],"Evaluate the frozen parameters on new 2026 dates and held-out strikes"),
        ("fit",[],"Fit on data through 2025 and export parameters"),
        ("reproduce",["optimize"],"Run development, freeze the model, and price the 2026 holdouts"),
        ("price",["quote"],"Price puts or calls at one observed close"),
        ("doctor",[],"Show the native backend and CUDA availability"),
        ("selftest",[],"Check analytical prices, CPU/GPU agreement when applicable, and convex slices")):
        q=subs.add_parser(name,aliases=aliases,help=doc)
        q.set_defaults(action=name)
        q.add_argument("--backend",choices=("auto","cpu","cuda"),default="auto")
        if name not in ("doctor","selftest"):
            q.add_argument("--data",type=Path,default=ROOT)
            q.add_argument("--quiet",action="store_true")
        if name in ("fit","benchmark","reproduce"):
            q.add_argument("--out",type=Path,default=Path("better-garch-results"))
        if name in ("benchmark","reproduce","price"):
            q.add_argument("--precision",choices=("reference","high"),default="reference",
                           help="Registered primary numerics or the higher-budget sensitivity preset")
        if name in ("benchmark","price"):
            q.add_argument("--params",type=Path,help="Optional frozen_v2.json from a prior fit")
        if name in ("benchmark","reproduce"):
            for arg in ("paths","state-paths","fit-paths","surface-paths","seed"):
                q.add_argument("--"+arg,type=int,help="Override the registered numerical setting for sensitivity analysis")
        if name=="price":
            q.add_argument("--date",required=True)
            q.add_argument("--series",required=True)
            q.add_argument("--strikes",nargs="+",type=float,required=True)
            q.add_argument("--mode",choices=("prior","local","smile"),default="smile")
            q.add_argument("--model",choices=DISPLAY,default="Better")
            q.add_argument("--side",choices=("put","call"),default="put")
    q=subs.add_parser("download",help="Regenerate archived quotes and TAIEX closes from TAIFEX/TWSE")
    q.set_defaults(action="download")
    q.add_argument("--cache",type=Path,default=Path("raw-cache"))
    q.add_argument("--out",type=Path,required=True)
    q.add_argument("--verify-reference",action="store_true")
    q.add_argument("--quiet",action="store_true")
    args=p.parse_args()
    if args.action=="download":
        print("Book rows:",build_books(args.cache,args.out,args.quiet))
        if args.verify_reference:
            for name in ("books.csv.gz","spot_v2.csv.gz"):
                if _hash(args.out/name)!=_hash(ROOT/name):
                    raise ValueError("Public source projection changed: "+name)
            print("Both normalized datasets match the reference SHA-256.")
        return
    with Engine(args.backend) as engine:
        print("Backend:",engine.name,flush=True)
        if engine.reason: print("CUDA:",engine.reason,flush=True)
        if args.action=="doctor":
            import platform
            print("Python",platform.python_version(),platform.platform())
            print("GPU binary: sm_86 machine code and PTX 8.5 for compatible drivers")
            return
        if args.action=="selftest":
            from .checks import verify
            from .validation import verify_slice
            verify(engine)
            print("Slice checks",verify_slice(engine))
            return
        if args.action in ("benchmark","price"):
            chosen=json.loads(args.params.read_text(encoding="utf-8")) if args.params else frozen()
        if args.action=="price":
            if args.precision=="high":
                chosen=dict(chosen,protocol=dict(chosen["protocol"],**HIGH))
            vals=price_at_close(engine,args.date,args.series,args.strikes,model=DISPLAY[args.model],
                                mode=args.mode,side=args.side,root=args.data,chosen=chosen,quiet=args.quiet)
            for k,v in zip(args.strikes,vals):
                print(f"{args.date} {args.series} {args.model} {args.mode} {args.side} K={k:g} price={v:.6f}")
            return
        args.out.mkdir(parents=True,exist_ok=True)
        if args.action in ("fit","reproduce"):
            chosen=freeze(engine,args.data,args.quiet)
            save(args.out/"frozen_v2.json",chosen)
            print("Frozen model",fingerprint(chosen),flush=True)
        seal(chosen,args.data,args.out)
        if args.action=="fit":return
        market=Market(engine,args.data,end=chosen["protocol"]["test"][1],quiet=args.quiet)
        overrides={k:getattr(args,k) for k in ("seed","paths","state_paths","fit_paths","surface_paths")}
        if args.precision=="high":
            for key in overrides:
                if overrides[key] is None:
                    overrides[key]=HIGH["eval_paths" if key=="paths" else key]
        rows,models,budgets=evaluate(engine,market,chosen,args.quiet,**overrides)
        info=report(rows,models,budgets,chosen,args.out,engine.name,args.quiet)
        save(args.out/"summary.json",info)
        for region in ("All","2026Q1","2026Q2","2026Q3","2026OctNov"):
            block=info["segments"].get(region)
            if block:
                rmse=block["metrics"]["rmse"]
                print(f"{region} ({block['n']} quotes), RMSE | "+
                      " | ".join(f"{k} {rmse[k]:.4f}" for k in ("HN_smile","HT_smile","Better_v2_smile")))
        print("Results",args.out.resolve())
