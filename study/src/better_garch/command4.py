"""Commands for two-speed TXO pricing and matched evaluation."""
import argparse
from pathlib import Path

from threadpoolctl import threadpool_limits

from .benchmark4 import DATA_FILES, run, seal
from .books import ROOT,build_books
from .cli import save
from .component_api import ALIASES,load_components,price_at_close
from .component_fit import train
from .december import extend
from .engine import Engine
from .night import build_night
from .short_panel import COHORTS,build_extra

PREVIOUS_COHORTS = {"replay":"regular_replay","new_regular":"december_replay",
                    "new_after_hours":"night_replay"}


def main():
    p=argparse.ArgumentParser(prog="better-garch",description="Two-speed GARCH for short-dated TXO puts")
    sub=p.add_subparsers(dest="action",required=True)
    for name,aliases,doc in (
        ("benchmark",["accuracy"],"Run the frozen model and paired comparisons"),
        ("optimize",["reproduce"],"Fit variance components and closing controls and run the paired benchmark"),
        ("fit",[],"Estimate the two speeds and common controls through 2025"),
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
        if name in ("benchmark","fit","optimize"):
            cmd.add_argument("--workers",type=int,choices=(1,2,3,4,5),default=1,
                             help="Parallel processes for fitting or pricing. Use one on a single GPU.")
        if name in ("benchmark","optimize","price","fit"):cmd.add_argument("--data",type=Path,default=ROOT)
        if name in ("benchmark","optimize","fit"):cmd.add_argument("--out",type=Path,default=Path("better-garch-v04"))
        if name in ("benchmark","optimize","price"):
            cmd.add_argument("--precision",choices=("high","reference"),default="high")
        if name in ("benchmark","optimize"):
            cmd.add_argument("--cohort",choices=("all",*COHORTS,*PREVIOUS_COHORTS),default="all")
        if name in ("benchmark","price"):cmd.add_argument("--params",type=Path)
        if name=="price":
            cmd.add_argument("--date",required=True);cmd.add_argument("--series",required=True)
            cmd.add_argument("--strikes",nargs="+",type=float,required=True)
            cmd.add_argument("--mode",choices=("prior","local","smile","raw-prior","raw-local","smile-v02"),default="smile")
            cmd.add_argument("--model",choices=ALIASES,default="Better")
            cmd.add_argument("--side",choices=("put","call"),default="put")
            cmd.add_argument("--shared",action="store_true",help="Use exactly the same smile weights for all models")
        if name=="download":
            cmd.add_argument("--cache",type=Path,default=Path("raw-cache"))
            cmd.add_argument("--out",type=Path,required=True);cmd.add_argument("--verify-reference",action="store_true")
    args=p.parse_args();cmd=args.canonical
    if cmd=="download":
        build_books(args.cache,args.out,args.quiet)
        extend(args.cache,args.out,args.out,args.quiet)
        build_night(args.cache,args.out,args.out,args.quiet)
        build_extra(args.cache,args.out,args.out,args.quiet)
        if args.verify_reference:
            for name in DATA_FILES:
                if (args.out/name).read_bytes()!=(ROOT/name).read_bytes():raise ValueError("Projection changed: "+name)
            print("All six exchange projections matched the reference.")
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
            from .validation4 import component_checks
            verify(engine)
            print("Surface checks",checks(engine))
            print("Component checks",component_checks(engine))
            return
        if cmd=="price":
            vals=price_at_close(engine,args.date,args.series,args.strikes,root=args.data,mode=args.mode,
                    side=args.side,model=args.model,quiet=args.quiet,precision=args.precision,common=args.shared,
                    components=load_components(args.params))
            for k,v in zip(args.strikes,vals):
                print(f"{args.date} {args.series} {args.model} {args.mode} {args.side} K={k:g} price={v:.8f}")
            return
        args.out.mkdir(parents=True,exist_ok=True)
        if cmd in ("optimize","fit"):
            if not args.quiet:
                print("Fitting the 2023-25 variance components, level and closing controls",flush=True)
            cfg=train(engine,args.data,args.workers,args.quiet)
            save(args.out/"frozen_v4.json",cfg)
        else:cfg=load_components(args.params)
        if cmd=="fit":
            seal(cfg,args.data,args.out)
        else:
            if not args.quiet:
                print("Scoring held-out 2026 strikes |",args.precision,"|",args.cohort,flush=True)
            cohort=PREVIOUS_COHORTS.get(args.cohort,args.cohort)
            run(engine,cfg,args.out,args.data,args.precision,cohort,args.workers,args.quiet)
        print("Results",args.out.resolve(),flush=True)
