"""Protocole numérique complémentaire pour Better-GARCH 0.7.0."""
import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
from pathlib import Path
import platform
import sys
from time import perf_counter
from threadpoolctl import threadpool_limits

from plan import (HERE, ROOT, P, B, PLAN_HASH, check_installation, check_release,
                  digest, require, write_json)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def measure(out, backend, ms, with_time):
    from better_garch.sobol7 import Stratified
    from experiment import fixed, timed
    from test_engine import cross_check
    with threadpool_limits(1):
        info = dict(protocol=PLAN_HASH, release=check_release(), backend=backend,
                    python=platform.python_version(), os=platform.platform(),
                    processor=platform.processor() or platform.machine(),
                    packages={x:metadata.version(x) for x in ("numpy","scipy","threadpoolctl","better-garch")},
                    started=stamp(), audit=check_installation(), time_ms=ms if with_time else None,
                    source_hashes={x:digest(HERE/x) for x in ["experiment.py","plan.py","test_engine.py"]})
        info["native_crosscheck"] = cross_check(backend)
        out.mkdir(exist_ok=False,parents=True)
        write_json(out/"start.json",info)
        start = perf_counter()
        with Stratified(backend) as e:
            info["device"] = e.name
            info["max_halves_error"] = fixed(e,out)
            info["fixed_elapsed_s"] = perf_counter()-start
        if with_time:
            start = perf_counter()
            with Stratified(backend) as e:
                timed(e,out,ms)
            info["timing_elapsed_s"] = perf_counter()-start
        info["finished"] = stamp()
        names = ["ref_draws.csv","halves.csv","prices.csv"]
        if with_time:
            names.extend(["time_log.csv","time_prices.csv"])
        info["files"]={name:digest(out/name) for name in names}
        write_json(out/"run.json",info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("all","fixed","horizons","verify","report","preflight"))
    parser.add_argument("--source",type=Path,default=ROOT/"results_v7",
                        help="results_v7 ou dossier de reproduction contenant numerics/")
    parser.add_argument("--backend",choices=("cpu","cuda"), default="cpu")
    parser.add_argument("--ms",type=int,default=B["milliseconds"],help="budget exploratoire par bras")
    parser.add_argument("--out",type=Path,help="dossier des mesures, neuf pour all et fixed")
    parser.add_argument("--dest",type=Path,help="dossier de synthèse pour report, horizons ou verify")
    a = parser.parse_args()
    out = (a.out or Path("jcf-run-"+a.backend)).resolve()
    if not 1 <= a.ms <= 5000:
        parser.error("Budget hors limites, 1 à 5000 ms")
    if a.action in ("all","fixed") and out.exists():
        parser.error("Dossier existant. Utiliser verify, report, ou un nouveau chemin --out.")
    if a.dest and a.action not in ("report","horizons","verify"):
        parser.error("--dest est réservé aux actions report, horizons et verify.")
    if a.action!="all" and a.ms!=B["milliseconds"]:
        parser.error("--ms est réservé à l'action all.")
    if a.action in ("fixed","all","verify","preflight","report"):
        check_release()
    if a.action == "preflight":
        from test_engine import cross_check
        print(check_installation())
        print("Écart natif maximum",cross_check(a.backend))
        print("OK |",P["id"],PLAN_HASH)
        return
    from summary import historical, analyse, compare
    if a.action=="horizons":
        dest = a.dest or a.out or Path("jcf-horizons")
        historical(a.source,dest,standalone=True)
        return
    if a.action in ("all","fixed"):
        historical(a.source,None)
        measure(out,a.backend,a.ms,a.action=="all")
    with threadpool_limits(1):
        if a.action == "verify":
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as tmp:
                new = Path(tmp)/"report"
                analyse(out,a.source,new)
                compare(new,a.dest or out/"report",include_time=True)
                compare(new,HERE/"reference",include_time=False)
            print("PASS | résultats déterministes comparés à la référence CPU, mesures locales vérifiées")
        else:
            dest = (a.dest if a.action=="report" else None) or out/"report"
            analyse(out,a.source,dest)
            print("Rapport",dest/"resultats.md")


if __name__=="__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, ArithmeticError) as error:
        sys.exit(str(error))
