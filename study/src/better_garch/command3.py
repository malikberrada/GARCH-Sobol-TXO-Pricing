"""Commands for the single-speed surface comparison."""
import argparse
import hashlib
import json
from pathlib import Path

from threadpoolctl import threadpool_limits

from .assessment import run
from .books import ROOT,build_books
from .cli import save
from .december import extend
from .engine import Engine
from .night import build_night
from .selection import fingerprint
from .surface_api import ALIASES,PRECISION,load_surface,price_at_close
from .surface_fit import train_surface


def seal(cfg,root,out):
    program=Path(__file__).parent
    names=("density.py","guide.py","regions.py","market.py","night.py","december.py","assessment.py","surface_fit.py",
           "surface_api.py","temporal.py","snapshot.py","packets.py","engine.py","cuda.py","command3.py","study.py","selection.py","accuracy.py","calibrated.py","books.py")
    def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
    data={k:digest(root/k) for k in ("books.csv.gz","spot_v2.csv.gz","december_spot.csv.gz","december_books.csv.gz","night.csv.gz")}
    obj={"frozen_sha256":fingerprint(cfg),"parent_sha256":cfg["parent_sha256"],"data_sha256":data,
         "code_sha256":{n:digest(program/n) for n in names},"primary":"RMSE in index points at same-data individually tuned surfaces",
         "identical_weights_check":"HN_common, HT_common, Better_common use identical ensemble weights within each book",
         "new_regular":"December 1 to 10, 2026","transfer":"consecutive-day after-hours reports, January to November 2026",
         "known_replay":"regular January-November results were known when the estimator was designed",
         "numerical_settings":"high preset primary, reference preset sensitivity","bootstrap":cfg["bootstrap"]}
    obj["precision"] = PRECISION.copy()
    obj["native_runtime_sha256"] = {p.name:digest(p) for p in sorted((program/"bin").glob("*")) if p.is_file()}
    native=program.parent/"native"
    if native.is_dir():
        obj["native_source_sha256"]={p.name:digest(p) for p in sorted(native.iterdir()) if p.is_file()}
    save(out/"pretest_v3.json",obj)
    return obj


def main():
    p=argparse.ArgumentParser(prog="better-garch",description="One-speed GARCH with bid–ask aware smile fitting")
    sub=p.add_subparsers(dest="action",required=True)
    for name,aliases,doc in (
        ("benchmark",["accuracy"],"Run the frozen model and paired comparisons"),
        ("optimize",["reproduce"],"Fit monthly surface weights and run the paired benchmark"),
        ("fit",[],"Fit all monthly vintages on visible development strikes"),
        ("price",["quote"],"Value a strike at a regular-session close"),
        ("doctor",[],"Identify the native backend"),
        ("selftest",[],"Run analytical, surface and backend checks"),
        ("download",[],"Rebuild the exchange data and check the projections")):
        cmd=sub.add_parser(name,aliases=aliases,help=doc)
        cmd.set_defaults(canonical=name)
        if name!="download":
            cmd.add_argument("--backend",choices=("auto","cpu","cuda"),default="auto")
        if name not in ("doctor","selftest"):
            cmd.add_argument("--quiet",action="store_true")
        if name in ("fit","optimize"):
            cmd.add_argument("--workers",type=int,choices=(1,2,3,4),default=1,
                             help="Prepare the four development strike masks concurrently")
        if name in ("benchmark","optimize","price","fit"):cmd.add_argument("--data",type=Path,default=ROOT)
        if name in ("benchmark","optimize","fit"):cmd.add_argument("--out",type=Path,default=Path("better-garch-v03"))
        if name in ("benchmark","optimize","price"):
            cmd.add_argument("--precision",choices=("high","reference"),default="high")
        if name in ("benchmark","optimize"):
            cmd.add_argument("--cohort",choices=("all","replay","new_regular","new_after_hours"),default="all")
        if name in ("benchmark","price"):cmd.add_argument("--params",type=Path)
        if name=="price":
            cmd.add_argument("--date",required=True);cmd.add_argument("--series",required=True)
            cmd.add_argument("--strikes",nargs="+",type=float,required=True)
            cmd.add_argument("--mode",choices=("prior","local","smile","smile-v02"),default="smile")
            cmd.add_argument("--model",choices=ALIASES,default="Better")
            cmd.add_argument("--side",choices=("put","call"),default="put")
            cmd.add_argument("--shared",action="store_true",help="Use exactly the same smile weights across the three models")
        if name=="download":
            cmd.add_argument("--cache",type=Path,default=Path("raw-cache"))
            cmd.add_argument("--out",type=Path,required=True);cmd.add_argument("--verify-reference",action="store_true")
    args=p.parse_args();cmd=args.canonical
    if cmd=="download":
        build_books(args.cache,args.out,args.quiet)
        extend(args.cache,args.out,args.out,args.quiet)
        build_night(args.cache,args.out,args.out,args.quiet)
        if args.verify_reference:
            for name in ("books.csv.gz","spot_v2.csv.gz","december_books.csv.gz","december_spot.csv.gz","night.csv.gz"):
                if (args.out/name).read_bytes()!=(ROOT/name).read_bytes():raise ValueError("Projection changed: "+name)
            print("All five exchange projections matched the reference.")
        return
    with Engine(args.backend) as engine, threadpool_limits(limits=1,user_api="blas"):
        print("Backend:",engine.name,flush=True)
        if engine.reason:print("CUDA:",engine.reason,flush=True)
        if cmd=="doctor":
            import platform
            print(platform.platform(),platform.python_version(),"| bundled PTX 8.5 and native sm_86 binary")
            return
        if cmd=="selftest":
            from .checks import verify
            from .validation3 import checks
            verify(engine);print("Surface checks",checks(engine))
            return
        if cmd=="price":
            vals=price_at_close(engine,args.date,args.series,args.strikes,root=args.data,mode=args.mode,
                    side=args.side,model=args.model,quiet=args.quiet,precision=args.precision,common=args.shared,
                    config=load_surface(args.params))
            for k,v in zip(args.strikes,vals):
                print(f"{args.date} {args.series} {args.model} {args.mode} {args.side} K={k:g} price={v:.8f}")
            return
        args.out.mkdir(parents=True,exist_ok=True)
        if cmd in ("optimize","fit"):
            cfg=train_surface(engine,args.data,args.quiet,args.workers)
            save(args.out/"frozen_v3.json",cfg)
        else:cfg=load_surface(args.params)
        seal(cfg,args.data,args.out)
        if cmd!="fit":run(engine,cfg,args.out,args.data,args.precision,args.cohort,args.quiet)
        print("Results",args.out.resolve(),flush=True)
