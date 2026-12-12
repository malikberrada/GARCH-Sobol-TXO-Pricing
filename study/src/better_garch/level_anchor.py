"""Condition the level of a two-speed prior on the published near-term variance estimate."""
import numpy as np

from .engine import array

def anchor_vector(two,one,strength,spread,physical):
    out=two.copy()
    old_v=one[5]*np.exp(one[6]+one[7])
    current=two[5]*np.exp(two[6]+two[7])
    target_h=one[5] if strength==1. else np.exp((1-strength)*np.log(two[5])+strength*np.log(one[5]))
    # Mark the common level with the same multiplier on both physical components,
    # while keeping a calibrated fraction of their historical separation.
    h0=two[5]
    for j in (16,17):
        out[j]=target_h*(1+spread*(two[j]/h0-1)) if physical else two[j]
    out[5]=(1-out[20])*out[16]+out[20]*out[17]
    target_v=current*np.exp(strength*np.log(old_v/current))
    out[7]=(one[6]+one[7]-two[6]) if strength==1. and physical else np.log(target_v/out[5])-out[6]
    return out

RULES=[(0.,1.,False)]+[(s,1.,False) for s in (.5,.85,1.)]+[
    (s,w,True) for s in (.5,.85,1.) for w in (.25,.35,.50,.70,1.)]

def fit_anchor(engine,root,cfg,quiet=False):
    from .accuracy import frozen
    from .component_api import state_stream
    from .components import VarianceComponents
    from .market import Market
    from .progress import Progress
    base=frozen();spec=VarianceComponents(**cfg["chosen"]);num={"state_paths":256,"eval_paths":1024,"seed":7841}
    results=[];refs=[];dates=[];steps=[]
    for fold in (1,2):
        m=Market(engine,root,end="2026-01-01",fold=fold,quiet=quiet)
        two=dict(state_stream(engine,m,"TwoSpeed",spec,num,base));one=dict(state_stream(engine,m,"OneSpeed",spec,num,base))
        books=[c for d in m.days if d>="2025" for c in m.daily[d] if len(c.targets)]
        bar=Progress("Preservation of the prior level by maturity and date",len(books),not quiet,"books")
        for i,c in enumerate(books,1):
            d=c.day;a=two[d];b=one[d]
            fd=c.forward*c.discount;k=array(c.targets.strike/c.forward)
            er=fd*engine._price(b,c.steps,k,num["eval_paths"],num["seed"])-c.targets.mid
            forecasts=[]
            for s,spread,phy in RULES:
                init=anchor_vector(a,b,s,spread,phy)
                forecasts.append(fd*engine._price(init,c.steps,k,num["eval_paths"],num["seed"])-c.targets.mid)
            results.append(np.asarray(forecasts).T);refs.extend(er);dates.extend([d]*len(er));steps.extend([c.steps]*len(er))
            bar.update(i)
    e=np.concatenate(results);ref=np.asarray(refs);dates=np.asarray(dates);steps=np.asarray(steps)
    # Near-term price preservation is assessed on each date as well as each horizon.
    # A 5% daily RMS price displacement is a calibration budget relative to the
    # reference's errors. The final non-inferiority diagnostic uses paired test errors.
    daily=[]
    for date in np.unique(dates):
        mask=dates==date
        delta=np.mean((e[mask]-ref[mask,None])**2,axis=0)**.5
        daily.append(delta/max(np.mean(ref[mask]**2)**.5,1.))
    drift=np.quantile(daily,.90,axis=0)
    masks=[np.ones(len(e),bool),steps==1,steps>1,*[np.char.startswith(dates,'2025-'+str(j).zfill(2)) for j in range(1,13)]]
    ratio=np.asarray([np.sqrt(np.mean(e[m]**2,axis=0)/np.mean(ref[m]**2)) for m in masks if m.any()])
    risk=.4*ratio[0]+.25*ratio[1:3].mean(axis=0)+.2*np.quantile(ratio[3:],.9,axis=0)+.15*ratio[1:3].max(axis=0)
    eligible=drift<=.05
    if eligible.any():idx=int(np.argmin(np.where(eligible,risk,np.inf)))
    else:idx=int(np.argmin(drift))
    return {"chosen":RULES[idx],"daily_relative_displacement_q90":drift.tolist(),"risk":risk.tolist(),
            "rules":RULES,"budget":.05,"mask":[1,2],"validation_quotes":len(e)}

