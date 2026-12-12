"""Common smile experiment. The 0.5 pricing engine and the 0.5 study remain accessible."""
import argparse
import json
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from .pricing6 import price6
from .stratified import Stratified
from .trial6 import trial,audit,BASE,POLICIES
from .curves6 import build_curves
from .residual6 import make_bank
from .learn6 import fit_weights,vector,read_fit
from .confirm6 import verify,confirm
from .cli import save
from .progress import Progress

__version__='0.6.0'
__all__=['price6','Stratified','main','__version__']

def refit(out,backend,workers,quiet):
    work=out/'work'
    build_curves(work/'guides',backend,workers,quiet,masks=range(4))
    make_bank(work/'guides',work/'bank',workers,quiet,masks=range(4))
    cfg=fit_weights(work/'bank',out/'refit.json')
    old=read_fit()
    if cfg['methods']!=old['methods'] or cfg['models']!=old['models']:
        raise ValueError('Refit schema drift')
    delta=max(float(np.max(abs(vector(cfg,s)-vector(old,s)))) for s in [1,2])
    info=dict(max_abs_difference=delta,backend=backend,identical_catalog=True,
          counts=[cfg['fit'][k]['quotes'] for k in ['1','2-5']],used_for_test='packaged coefficients')
    save(out/'refit_check.json',info)
    print(json.dumps(info))
    if info['counts']!=[2458,7996] or not np.isfinite(delta) or (backend=='cpu' and delta>1e-5):
        raise RuntimeError('Refit drift. Inspect refit_check.json before running the benchmark.')

def print_metrics(rows):
    print('Common smile | RMSE (index points) | n='+str(rows[0]['quotes']))
    for x in rows:print(f"  {x['model']:12s} {x['rmse']:.7f}")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['benchmark','all','report','verify','price','fit','rates','history','rotation','confirm'])
    p.add_argument('--out',type=Path,default=Path('replay6'))
    p.add_argument('--backend',choices=['cpu','cuda'],default='cpu')
    p.add_argument('--workers',type=int,default=None)
    p.add_argument('--quiet',action='store_true')
    p.add_argument('--refit',action='store_true',help='Check all 106 smoother coefficients per horizon before evaluation')
    p.add_argument('--day',default='2026-01-02')
    p.add_argument('--series',default='202601F2')
    p.add_argument('--strikes',type=float,nargs='+',default=[27550.])
    p.add_argument('--mode',choices=POLICIES,default='common')
    p.add_argument('--model',choices=BASE,default='TwoSpeed')
    p.add_argument('--side',choices=['put','call'],default='put')
    args=p.parse_args(argv)
    if args.workers is not None and args.workers<1:p.error('Use at least one worker')
    if args.refit and args.action not in ('benchmark','all'):p.error('Use --refit with benchmark or all')
    out=args.out;bk=args.backend;quiet=args.quiet
    w=args.workers or (1 if bk=='cuda' else 5)
    action=args.action
    lock=verify()
    if action=='verify':
        print('Verified 0.5 engine and 0.6 smile lock | '+str(len(lock['files']))+' added files')
        return
    if action=='confirm':
        if bk!='cpu' or args.workers is not None:p.error('Fixed CPU reference for the secondary 2027 study')
        print(confirm(out,quiet));return
    if action=='report':
        for s in ['main','pilot']:print_metrics(audit(out/s,quiet))
        return
    if action=='price':
        with Stratified(bk) as e,threadpool_limits(1):
            y=price6(e,args.day,args.series,args.strikes,model=args.model,side=args.side,mode=args.mode)
            print(json.dumps(dict(day=args.day,series=args.series,strikes=args.strikes,prices=y.tolist(),backend=e.name)))
        return
    out.mkdir(parents=True,exist_ok=True)
    if action=='rotation' and not (out/'main'/'run.json').exists():
        p.error('Run benchmark under this output directory first')
    steps=(['fit'] if args.refit else [])+(['benchmark','rotation','rates','history'] if action=='all' else [action])
    pg=Progress('Better-GARCH 0.6',len(steps),not quiet,'stages')
    with threadpool_limits(1):
        for i,step in enumerate(steps,1):
            if not quiet:print(f'[{i}/{len(steps)}] {step} | {bk} | {w} workers',flush=True)
            if step=='fit':refit(out,bk,w,quiet)
            if step=='benchmark':
                for tag in ('main','pilot'):
                    print_metrics(trial(out/tag,bk,w,quiet,pilot=(tag=='pilot')))
            if step=='rotation':
                from .folds6 import rotate
                from .score6 import evaluate
                audit(out/'main',quiet)
                work=out/'work'/'folds'
                rotate(work,bk,w,quiet)
                print(evaluate(work,out/'main',out/'ablation',quiet))
            if step=='rates':
                from .path6 import ratebank
                from .competition6 import competition
                work=out/'work'/'paths'
                ratebank(work,bk,w,quiet)
                print(competition(work,out/'persistence',quiet))
            if step=='history':
                from .history6 import historybank,historical
                work=out/'work'/'past'
                historybank(work,bk,w,quiet)
                print(historical(work,out/'history',quiet))
            pg.update(i,step,True)

if __name__=='__main__':main()
