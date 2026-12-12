import argparse
import json
import os
import tempfile
from pathlib import Path

from .engine import Engine
from .study import DATA, Panel, fit, run


def save(path, value):
    with tempfile.NamedTemporaryFile("w",encoding="utf-8",delete=False,dir=path.parent) as fp:
        json.dump(value,fp,indent=2,allow_nan=False)
    os.replace(fp.name,path)


def legacy_main():
    parser=argparse.ArgumentParser(prog="better-garch",description="TAIEX short-dated OTM put pricing")
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ["doctor","fit","benchmark","reproduce","selftest"]:
        p=sub.add_parser(name)
        p.add_argument("--backend",choices=("auto","cpu","cuda"),default="auto")
        if name in ("fit","benchmark","reproduce"):
            p.add_argument("--out",type=Path,default=Path("better-garch-run"))
            p.add_argument("--data",type=Path,default=DATA)
            p.add_argument("--quiet",action="store_true")
        if name in ("benchmark","reproduce"):
            p.add_argument("--paths",type=int,default=2048)
            p.add_argument("--score-paths",type=int,default=256)
            p.add_argument("--seed",type=int,default=1069)
        if name=="benchmark":
            p.add_argument("--params",type=Path,default=DATA/"frozen.json")
    p=sub.add_parser("price",help="Price a quoted series with its filtered historical state")
    p.add_argument("--backend",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--date",required=True)
    p.add_argument("--series",required=True)
    p.add_argument("--strikes",nargs="+",type=float,required=True)
    p.add_argument("--model",choices=("Better","Mixture","HT","HN","TwoSpeed"),default="Better")
    p.add_argument("--paths",type=int,default=2048)
    p=sub.add_parser("download",help="Rebuild the data snapshot from public TAIFEX/TWSE files")
    p.add_argument("--verify-reference",action="store_true")
    p.add_argument("--cache",type=Path,default=Path("raw-cache"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--quiet",action="store_true")
    args=parser.parse_args()
    if args.cmd=="download":
        from .acquire import build
        print("Retained puts:",build(args.cache,args.out,args.quiet))
        if args.verify_reference:
            def digests(folder):
                return json.loads((folder/"sources.json").read_text(encoding="utf-8"))["sha256"]
            if digests(args.out)!=digests(DATA):
                raise ValueError("Rebuilt quote or index projection differs from the bundled data")
            print("Both normalized datasets match their reference SHA-256.")
        return
    if args.cmd in ("benchmark","reproduce") and any(x<2 or x&(x-1) for x in (args.paths,args.score_paths)):
        parser.error("path counts must be powers of two >= 2")
    with Engine(args.backend) as engine:
        print("Backend:",engine.name,flush=True)
        if engine.reason: print("CUDA availability:",engine.reason,flush=True)
        if args.cmd=="doctor":
            import platform
            from .engine import BIN
            print("Python",platform.python_version(),platform.platform())
            print("CUDA binary",BIN/"engine.ptx","| PTX 8.5, compute capability >= 7.5")
            return
        if args.cmd=="price":
            from .calibrated import state_at_close
            panel=Panel(engine)
            state=state_at_close(engine,args.date,args.model,panel=panel,quiet=False)
            book=next((b for b in panel.daily[args.date] if b.series==args.series),None)
            if book is None:
                raise ValueError("Series unavailable. Observed: "+", ".join(b.series for b in panel.daily[args.date]))
            prices=state.price(engine,book.forward,args.strikes,book.steps,book.discount,paths=args.paths)
            for k,val in zip(args.strikes,prices):
                print(f"{args.date} {args.series} put K={k:g} F={book.forward:.4f} steps={book.steps} price={val:.6f}")
            return
        if args.cmd=="selftest":
            from .checks import verify
            verify(engine)
            return
        args.out.mkdir(parents=True,exist_ok=True)
        panel=Panel(engine,args.data,args.quiet)
        if args.cmd in ("fit","reproduce"):
            chosen=fit(engine,panel,args.quiet)
            save(args.out/"frozen.json",chosen)
            print("Calibration saved:",args.out/"frozen.json",flush=True)
            if args.cmd=="fit": return
        else:
            chosen=json.loads(args.params.read_text(encoding="utf-8"))
        result=run(engine,panel,chosen,args.out,args.paths,args.score_paths,args.seed,args.quiet)
        save(args.out/"summary.json",result)
        for segment,r in result["segments"].items():
            print(segment,r["n"]," | ".join(f"{k} {v:.4f}" for k,v in r["rmse"].items()))
        print("Results:",args.out.resolve())


def main():
    import sys
    if len(sys.argv)>1 and sys.argv[1]=="v05":
        del sys.argv[1]
        from .command5 import main as run
        return run()
    if len(sys.argv)>1 and sys.argv[1]=="legacy":
        del sys.argv[1]
        return legacy_main()
    if len(sys.argv)>1 and sys.argv[1]=="v02":
        del sys.argv[1]
        from .command import main as run
    elif len(sys.argv)>1 and sys.argv[1]=="v03":
        del sys.argv[1]
        from .command3 import main as run
    else:
        from .command4 import main as run
    return run()
