"""CLI for the 0.5 study. No use of evaluation labels for model selection."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from .books import ROOT
from .cli import save
from .experiment import study,parameters,MODELS,MODES,price5
from .rate_search import shared_price, fit_rates, matched, symmetric
from .stratified import Stratified
from .progress import Progress


def refit(out,backend,workers,quiet):
    from .tails import train
    out.mkdir(exist_ok=True,parents=True)
    scales=train(backend,workers=workers,quiet=quiet)
    rates=fit_rates(backend,workers,quiet)
    save(out/'frozen_v5.json',scales)
    save(out/'rates_v5.json',rates)
    def selected(obj):
        return {name:{term:value['scales'] for term,value in group.items()}
                for name,group in obj['fitted'].items()}
    expected=json.loads((ROOT/'rates_v5.json').read_bytes())['chosen']
    matches=(selected(scales)==selected(parameters()) and rates['chosen']==expected)
    save(out/'selection.json',dict(scales=selected(scales),rates=rates['chosen'],matches=matches))
    if not matches:
        raise RuntimeError('Selection changed. Saved refit for investigation. Frozen study unchanged.')
    return dict(scales=selected(scales),rates=rates['chosen'],matches=matches)


def analyze(folder,legacy,quiet):
    from .robust import report
    from .attribution import attribution,planning
    verdict=report(folder,quiet)
    if verdict['sample'].startswith('retrospective'):
        planning(folder)
        if json.loads((folder/'run.json').read_bytes())['scope']=='all':
            from .transport import transport
            transport(folder,quiet)
        if legacy.is_dir():attribution(folder,legacy,quiet)
        elif not quiet:print('For the 0.4 comparison supply --legacy results_v4/high',flush=True)
    return verdict


def main(argv=None):
    p=argparse.ArgumentParser(prog='better-garch-study',description=__doc__)
    commands=('benchmark','report','fit','rates','shared','seeds','convergence','hardware',
              'pilot','mechanism','selftest','confirm','all','price','verify')
    p.add_argument('cmd',choices=commands)
    p.add_argument('--backend',choices=('cpu','cuda','both'),default='cpu',
                   help='both is restricted to matched hardware tests')
    p.add_argument('--workers',type=int,help='default up to 6 on CPU, 1 on GPU')
    p.add_argument('--out',type=Path,default=Path('run-050'))
    p.add_argument('--legacy',type=Path,default=Path('results_v4/high'))
    p.add_argument('--quiet',action='store_true')
    p.add_argument('--refit',action='store_true',help='verify both 2025 selections before all or benchmark')
    p.add_argument('--day')
    p.add_argument('--series')
    p.add_argument('--strikes',type=float,nargs='+')
    p.add_argument('--model',choices=(*MODELS,'SharedOne','SharedTwo','SharedCollapsed'),default='TwoSpeed')
    p.add_argument('--side',choices=('put','call'),default='put')
    p.add_argument('--mode',choices=MODES,default='local')
    a=p.parse_args(argv)
    if a.backend=='both' and a.cmd!='hardware':p.error('Use --backend both for hardware only')
    if a.refit and a.cmd not in ('all','benchmark'):p.error('Use --refit with all or benchmark')
    if a.workers is None:a.workers=min(6,os.cpu_count() or 1) if a.backend=='cpu' else 1
    if a.workers<1:p.error('Need at least one worker')
    kw=dict(backend=a.backend,workers=a.workers,quiet=a.quiet)
    start=perf_counter()
    out=a.out
    from .forward_test import check_lock,confirm
    from .validation5 import check5
    from .sensitivity import sensitivity
    from .hardware import latency
    from .convergence import convergence
    from .pilot import run_pilot
    from .mechanism import mechanism
    if a.cmd=='confirm':
        try:result=confirm(out,**kw)
        except (FileExistsError,RuntimeError) as ex:p.error(str(ex))
        print(json.dumps(result,indent=2))
        return
    if a.cmd=='price':
        if not all((a.day,a.series,a.strikes)):p.error('Provide --day --series --strikes')
        with Stratified(a.backend) as e:
            args=(e,a.day,a.series,a.strikes)
            if a.model.startswith('Shared'):
                if a.mode!='local':p.error('Shared models have local mode only')
                v=shared_price(*args,model=a.model,side=a.side)
            else:v=price5(*args,mode=a.mode,model=a.model,side=a.side)
            print(json.dumps(dict(model=a.model,side=a.side,mode=a.mode,backend=e.name,
                                  day=a.day,series=a.series,strikes=a.strikes,prices=v.tolist()),indent=2))
        return
    jobs=['selftest','benchmark','seeds','rates','shared','mechanism','pilot','convergence','hardware'] if a.cmd=='all' else [a.cmd]
    if a.refit:jobs.insert(0,'fit')
    pg=Progress('Better-GARCH 0.5.0 | '+a.backend,len(jobs),not a.quiet,'stages')
    for i,cmd in enumerate(jobs):
        pg.update(i,cmd,True)
        if cmd=='verify':
            lock=check_lock()
            result=dict(verified=len(lock['package']),start=lock['start'],end=lock['end'])
        elif cmd=='selftest':
            result=check5(a.backend)
            (out/a.backend).mkdir(parents=True,exist_ok=True)
            save(out/a.backend/'selftest.json',result)
        elif cmd=='fit':result=refit(out/'fit',**kw)
        elif cmd in ('benchmark','report'):
            folder=out/'high'
            if cmd=='benchmark':
                check_lock()
                study(folder,**kw)
            if (out/'run.json').is_file() and cmd=='report':folder=out
            result=analyze(folder,a.legacy,a.quiet)
        elif cmd=='seeds':result=sensitivity(out/'stability',**kw)
        elif cmd=='rates':result=matched(out/'rates',**kw)
        elif cmd=='shared':result=symmetric(out/'shared',**kw)
        elif cmd=='mechanism':result=mechanism(out/'mechanism',a.backend,a.quiet)
        elif cmd=='pilot':result=run_pilot(out/'pilot',**kw)
        elif cmd=='convergence':result=convergence(out/a.backend,a.backend,a.quiet)['summary']
        elif cmd=='hardware':result=latency(out/a.backend,a.backend,a.quiet)['summary']
        print(json.dumps({cmd:result},indent=2,allow_nan=False),flush=True)
    pg.update(len(jobs),'complete',True)
    if not a.quiet:print(f'Finished in {perf_counter()-start:.1f}s | {out.resolve()}',flush=True)


if __name__=='__main__':
    main()
