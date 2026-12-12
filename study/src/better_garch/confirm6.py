"""Separate secondary 2027 H1 evaluation with a common smile, without changing the 0.5 study."""
import json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from .forward_test import check_lock,digest,extend,window_closed,FIRST,LAST,RELEASE
from .books import ROOT
from .folds6 import NAMES,compute
from .score6 import join,score
from .cli import save

def verify():
    check_lock()
    lock=json.loads((ROOT/'smile_lock6.json').read_bytes())
    if [FIRST,LAST,RELEASE]!=lock['dates'] or list(NAMES)!=lock['models']:
        raise ValueError('Changed dates or family')
    for name,sha in lock['files'].items():
        if digest(ROOT.parent/name)!=sha:raise ValueError('Changed research input '+name)
    return lock

def confirm(out,quiet=False):
    lock=verify()
    if not window_closed():raise RuntimeError('Available after 2027 H1, from 2027-07-01 Taiwan time.')
    out=Path(out)
    if (out/'decision.json').exists() or (out/'paired.csv.gz').exists():
        raise FileExistsError('Preserve the completed test.')
    out.mkdir(parents=True,exist_ok=True)
    save(out/'protocol.json',lock)
    root=extend(out,quiet)
    work=out/'fits';work.mkdir(exist_ok=True)
    # CPU is the reference to avoid outcome-dependent choice of backend.
    jobs=[(None,n,work,'cpu',quiet,root,FIRST,RELEASE) for n in NAMES]
    with ProcessPoolExecutor(max_workers=3,mp_context=get_context('spawn')) as pool:
        list(pool.map(compute,jobs))
    rows=join(work,'reserve')
    if not rows:
        result=dict(dates=0,quotes=0,sufficient_dates=False,references=False,speeds=False)
        save(out/'decision.json',result)
        return result
    if any(not FIRST<=r[1]<=LAST for r in rows):raise ValueError('Invalid evaluation dates')
    return score(rows,out,quiet)
