"""Strike-dependent convex combinations, selected on separately masked visible strikes."""
import numpy as np

from .density import DensitySlice,Settings
from .packets import NAMES
from .progress import Progress
from .surface_fit import _compress,_weights,liquidity,vintage

BLENDS=(0.,.35,.70,1.)
CENTERS=(.943,.972,.995)


def partition(k):
    return np.stack([np.interp(k,CENTERS,row) for row in np.eye(3)],axis=-1)


def _decode(weight,n):
    w=np.zeros(n)
    for i,v in weight:w[i]=v
    return w


def fit_regions(train,val,model,methods,quiet=False):
    pg=Progress("Regional price corrections on hidden development strikes",12,not quiet,"vintages")
    for i,(month,fit) in enumerate(model["monthly"].items(),1):
        history=[]
        for panel in (train,val):
            e,h,sp,dt,ratio=panel
            mask=(dt>=fit["training_start"])&(dt<month+"-01")
            history.append((e[mask],h[mask],sp[mask],partition(ratio[mask])))
        result={}
        for one,label in ((True,"1"),(False,"2-5")):
            for wide,t in ((False,"tight"),(True,"wide")):
                cell=label+"_"+t;threshold=fit["threshold"][label]
                output=[]
                for g in range(3):
                    by=[]
                    for e,h,sp,b in history:
                        ix=((h==1)==one)&((sp>threshold)==wide)
                        weight=.20+.80*b[ix,g]**2
                        arr=e[ix]*np.sqrt(weight)[:,None,None]
                        by.append(np.stack([a.T@a/weight.sum() for a in np.transpose(arr,(1,0,2))]))
                    ga,gv=by
                    selected={}
                    def combine(candidates,loss):
                        risk=np.asarray([w@loss@w for w in candidates])
                        coeff=np.exp(-np.clip((risk/risk.min()-1.)/.012,0.,80.))
                        return (coeff/coeff.sum())@np.asarray(candidates)
                    previous=fit["cells"][cell]
                    mainstream=_decode(previous["common"],len(methods))
                    cands=[mainstream]
                    for scope in ("all","native","density"):
                        w=_weights(ga.mean(axis=0),methods,scope)
                        cands.extend([w,.5*w+.5*mainstream])
                    com=combine(cands,gv.mean(axis=0))
                    selected["common"]=_compress(com)
                    for j,n in enumerate(NAMES):
                        orig=_decode(previous[n],len(methods))
                        xs=[orig,com,.5*(orig+com)]
                        for scope in ("all","native","density"):
                            w=_weights(ga[j],methods,scope)
                            xs.extend([w,.65*w+.35*com])
                        selected[n]=_compress(combine(xs,gv[j]))
                    output.append(selected)
                result[cell]=output
        fit["regions"]=result
        pg.update(i,month)
    return model


def alternatives(sur,cfg,n):
    s=sur["native"];c=s.chain
    h="1" if c.steps==1 else "2-5"
    fit=vintage(cfg,c.day)
    cell=h+("_wide" if liquidity(c)>fit["threshold"][h] else "_tight")
    original=fit["cells"][cell];regions=fit["regions"][cell]
    keys=("common",n)
    ids=sorted(set(i for mix in [original,*regions] for key in keys for i,w in mix[key]))
    pool={}
    for i in ids:
        method=Settings(**cfg["settings"][i])
        pool[i]=sur[method.guide].curve(method)
    b=partition(s.grid)
    result={}
    for key in keys:
        whole=sum(w*pool[i] for i,w in original[key])
        local=sum(b[:,j]*sum(w*pool[i] for i,w in region[key]) for j,region in enumerate(regions))
        result[key]=(whole,s.engine.convex_put(s.grid,local))
    return result


def choose_strength(engine,packets,model,quiet=False):
    rows=[];dates=[];steps=[]
    pg=Progress("Fourth-mask validation after convex projection",len(packets),not quiet,"books")
    for i,b in enumerate(packets,1):
        c=b.chain;vals=[]
        for n in NAMES:
            sur={k:DensitySlice(engine,c,b.grid,v) for k,v in (("native",b.priors[n]),("adapted",b.guides[n]))}
            opts=alternatives(sur,model,n)
            each=[]
            for key in ("common",n):
                a,reg=opts[key]
                base=sur["native"].points(a,c.targets.strike)-c.targets.mid
                extra=sur["native"].points(reg,c.targets.strike)-c.targets.mid-base
                each.append([base+w*extra for w in BLENDS])
            vals.append(each)
        rows.append(np.transpose(vals,(3,0,1,2)))
        dates.extend([c.day]*len(c.targets));steps.extend([c.steps]*len(c.targets))
        pg.update(i,c.day)
    e=np.concatenate(rows);dt=np.asarray(dates);h=np.asarray(steps)
    for month,fit in model["monthly"].items():
        ix=(dt>=fit["training_start"])&(dt<month+"-01")
        fit["last_fourth_mask_quote"]=str(max(dt[ix]))
        fit["regional_strength"]={}
        for single,name in ((True,"1"),(False,"2-5")):
            mask=ix&((h==1)==single)
            loss=np.mean(e[mask]**2,axis=0)
            def weight(v):
                p=np.exp(-np.clip((v/v.min()-1.)/.0015,0,80))
                return float(p@BLENDS/p.sum())
            cell={"common":weight(loss[:,0,:].mean(axis=0))}
            cell.update({n:weight(loss[j,1,:]) for j,n in enumerate(NAMES)})
            fit["regional_strength"][name]=cell
    return model


def evaluate_slices(sur,cfg,n):
    opt=alternatives(sur,cfg,n)
    c=sur["native"].chain
    strength=vintage(cfg,c.day)["regional_strength"]["1" if c.steps==1 else "2-5"]
    return {key:(1-strength[key])*a+strength[key]*b for key,(a,b) in opt.items()}
