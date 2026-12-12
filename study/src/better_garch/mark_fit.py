"""Fit common regularization strengths to masked 2025 quotes for each maturity group."""
import numpy as np
from .accuracy import frozen
from .component_api import local_params,state_stream,_family
from .components import VarianceComponents
from .engine import array
from .market import Market
from .progress import Progress
from .refine import closing_adjustment,moved
from .surface_api import load_surface,conditioned

STRENGTHS=(0.,.5,1.)
NAMES=("HN","HT","OneSpeed","TwoSpeed")


def fit_marks(engine,root,components,quiet=False):
    parent=frozen();surface=load_surface()
    surface["monthly"]={"2026-01":surface["monthly"]["2026-01"]}
    spec=VarianceComponents(**components["chosen"])
    num={"state_paths":128,"fit_paths":256,"surface_paths":1024,"eval_paths":2048,"seed":7841}
    # Four-way comparisons on a disjoint, permanently authorized pseudo-target group.
    m=Market(engine,root,end="2026-01-01",fold=3,quiet=quiet)
    h={n:dict(state_stream(engine,m,n,spec,num,parent)) for n in NAMES}
    books=[c for d in m.days if d>="2025" for c in m.daily[d] if len(c.targets)]
    ss=np.zeros((2,len(NAMES),3,3));counts=np.zeros(2,dtype=int)
    bar=Progress("Check parametric and smile refinement on the fourth development mask",len(books),not quiet,"books")
    for i,c in enumerate(books,1):
        group=int(c.steps>1);counts[group]+=len(c.targets)
        k=array(c.targets.strike/c.forward);fd=c.forward*c.discount
        for j,name in enumerate(NAMES):
            base,flex=local_params(engine,h[name][c.day],c,name,num,parent)
            dl=closing_adjustment(engine,base,c,num)
            df=dl if np.array_equal(base,flex) else closing_adjustment(engine,flex,c,num)
            for t,strength in enumerate(STRENGTHS):
                val=engine._price(moved(base,strength*dl),c.steps,k,num["eval_paths"],num["seed"])*fd
                dist,curves=conditioned(engine,c,moved(flex,strength*df),surface,_family(name),num)
                prices=[val,dist.points(curves["common"],c.targets.strike),dist.points(curves[_family(name)],c.targets.strike)]
                err=np.asarray(prices)-c.targets.mid
                ss[group,j,:,t]+=np.sum(err*err,axis=1)
        bar.update(i,c.day)
    cfg={"strengths":STRENGTHS,"models":NAMES,"counts":counts.tolist(),"validation_rmse":np.sqrt(ss/counts[:,None,None,None]).tolist()}
    for g,label in enumerate(("1","2-5")):
        ratio=np.sqrt(ss[g]/ss[g,:,:,:1])
        selected={}
        for cols,tag in [([0],"local"),([1,2],"smile")]:
            risk=ratio[:,cols,:]
            criterion=.65*risk.mean(axis=(0,1))+.35*risk.max(axis=(0,1))
            selected[tag]=STRENGTHS[int(np.argmin(criterion))]
        cfg[label]=selected
    return cfg
