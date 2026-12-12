"""Joint and separately tuned calibration of the same candidate surface family."""
from dataclasses import asdict

import numpy as np
from scipy.optimize import minimize

from .accuracy import frozen
from .books import ROOT
from .density import DensitySlice,settings
from .market import Market
from .packets import NAMES,packet_stream
from .progress import Progress
from .selection import fingerprint


def liquidity(c):
    obs=c.wide
    if len(obs)==0:return .01
    k=obs.strike/c.forward
    keep=np.argsort(abs(k-.991))[:9]
    return float(np.median((obs.ask[keep]-obs.bid[keep])/c.forward))


def error_panel(engine,packets,methods,quiet=False):
    res,step,spread,days,ratios=[],[],[],[],[]
    pg=Progress("Price hidden development strikes",len(packets),not quiet,"books")
    for i,book in enumerate(packets,1):
        c=book.chain
        across=[]
        for n in NAMES:
            surfaces={k:DensitySlice(engine,c,book.grid,v) for k,v in (("native",book.priors[n]),("adapted",book.guides[n]))}
            across.append([surfaces[cfg.guide].points(surfaces[cfg.guide].curve(cfg),c.targets.strike)-c.targets.mid for cfg in methods])
        res.append(np.transpose(across,(2,0,1)))
        step.extend([c.steps]*len(c.targets))
        spread.extend([liquidity(c)]*len(c.targets))
        days.extend([c.day]*len(c.targets))
        ratios.extend(c.targets.strike/c.forward)
        pg.update(i,c.day)
    return np.concatenate(res),np.array(step),np.array(spread),np.array(days),np.array(ratios)


def _compress(w):
    nz=np.flatnonzero(w>1.e-6)
    return [[int(k),float(w[k]/w[nz].sum())] for k in nz]


def _weights(gram,methods,scope="all"):
    diag=np.diag(gram)
    rank=np.argsort(diag,kind="stable")
    if scope=="native":rank=rank[[methods[j].guide=="native" for j in rank]]
    elif scope=="density":rank=rank[[methods[j].guide=="native" and methods[j].space in ("density","local") for j in rank]]
    # Keep the best members of each prior transform and retain the overall leaders.
    pool=set(rank[:14])
    for family in sorted({m.space for m in methods}):
        pool.update([j for j in rank if methods[j].space==family][:4])
    keep=np.array(sorted(pool),dtype=int)
    sub=gram[np.ix_(keep,keep)]/max(diag.min(),1.e-12)+.00035*np.eye(len(keep))
    initial=np.full(len(keep),1./len(keep))
    opt=minimize(lambda w:w@sub@w,initial,jac=lambda w:2*sub@w,method="SLSQP",
                 constraints=[{"type":"eq","fun":lambda w:w.sum()-1.,"jac":lambda w:np.ones_like(w)}],
                 bounds=[(0.,1.)]*len(keep),options={"maxiter":300,"ftol":1.e-12})
    if not opt.success:raise RuntimeError("Unable to fit convex surface weights: "+opt.message)
    w=np.zeros(len(diag));w[keep]=np.maximum(opt.x,0.)
    return w/w.sum()


def _grams(errors):
    return np.stack([v.T@v/len(v) for v in np.transpose(errors,(1,0,2))])


def fit_weights(training,validation,methods):
    e,h,sp=training[:3]
    ve,vh,vsp=validation[:3]
    out={"cells":{},"threshold":{},"audit":{}}
    for short,txt in [(True,"1"),(False,"2-5")]:
        mask=(h==1)==short
        vmask=(vh==1)==short
        threshold=float(np.median(sp[mask]))
        out["threshold"][txt]=threshold
        overall=_grams(e[mask])
        for hi,tag in [(False,"tight"),(True,"wide")]:
            cell=txt+"_"+tag
            ix=mask & ((sp>threshold)==hi)
            vix=vmask & ((vsp>threshold)==hi)
            group=_grams(e[ix])
            gv=_grams(ve[vix])
            # The validation mask chooses how much to pool liquidity states.
            def average_validated(items):
                losses=np.asarray([v for v,_ in items])
                weights=np.exp(-np.minimum((losses/losses.min()-1.)/.009,80.))
                weights/=weights.sum()
                return sum(t*w for t,(_,w) in zip(weights,items))

            shared=[]
            for shrink in (0.,.65,1.):
                gj=(1-shrink)*group+shrink*overall
                for scope in ("all","native","density"):
                    w=_weights(gj.mean(axis=0),methods,scope)
                    shared.append((float(w@gv.mean(axis=0)@w),w))
            common=average_validated(shared)
            chosen={'common':_compress(common)}
            audit={'n_train':int(ix.sum()),'n_validation':int(vix.sum()),
                   'common_rmse':float(np.sqrt(common@gv.mean(axis=0)@common))}
            for j,name in enumerate(NAMES):
                options=[(float(common@gv[j]@common),common)]
                for sh in (0.,.65,1.):
                    for scope in ("all","native","density"):
                        w=_weights((1-sh)*group[j]+sh*overall[j],methods,scope)
                        for z in (.5,1.):
                            blend=(1-z)*common+z*w
                            options.append((float(blend@gv[j]@blend),blend))
                best=average_validated(options)
                chosen[name]=_compress(best)
                audit[name]={"validation_rmse":float(np.sqrt(best@gv[j]@best))}
            out["cells"][cell]=chosen;out["audit"][cell]=audit
    return out


def _development_fold(engine, root, fold, quiet):
    parents = frozen()
    market = Market(engine, root, end="2026-12-01", fold=fold, quiet=quiet,
                    development_end="2026-12-01")
    packets = list(packet_stream(engine, market, parents, start="2024", end="2026-12-01",
                   fit_paths=256, curve_paths=1024, state_paths=256, seed=7841, quiet=quiet))
    if fold == 3:
        return packets
    return error_panel(engine, packets, settings(), quiet)


def _concurrent_fold(task):
    import os
    from threadpoolctl import threadpool_limits
    from .engine import Engine

    backend, root, fold, quiet = task
    os.environ["BETTER_GARCH_PROGRESS_LABEL"] = f"Mask {fold + 1}/4"
    with Engine(backend) as local, threadpool_limits(limits=1, user_api="blas"):
        return fold, _development_fold(local, root, fold, quiet)


def train_surface(engine, root=ROOT, quiet=False, workers=1):
    from .regions import fit_regions, choose_strength

    if workers not in (1, 2, 3, 4):
        raise ValueError("Select one through four workers for the four strike masks")
    pg = Progress("Independent development masks", 4, not quiet, "masks")
    built = {}
    if workers == 1:
        for fold in range(4):
            pg.update(fold, f"preparing mask {fold + 1}/4", force=True)
            built[fold] = _development_fold(engine, root, fold, quiet)
    else:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor, as_completed

        backend = "cuda" if engine.gpu else "cpu"
        tasks = [(backend, root, fold, quiet) for fold in range(4)]
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(_concurrent_fold, job) for job in tasks]
            for done, future in enumerate(as_completed(futures), 1):
                fold, value = future.result()
                built[fold] = value
                pg.update(done, f"finished mask {fold + 1}/4", force=True)
    pg.update(4, "four independent masks ready", force=True)
    methods = settings()
    training = [np.concatenate(parts) for parts in zip(built.pop(0), built.pop(1))]
    validation = built.pop(2)
    chosen = register(training, validation, methods, frozen(), quiet)
    fit_regions(training, validation, chosen, methods, quiet)
    return choose_strength(engine, built[3], chosen, quiet)


def register(training,validation,methods,parents,quiet=False):
    # Freeze each vintage using earlier dates only. Outer strikes are absent from both panels.
    monthly={}
    pg=Progress("Monthly surface weights using preceding dates",12,not quiet,"vintages")
    for m in range(1,13):
        month=f"2026-{m:02d}"
        cutoff=month+"-01"
        # Two years at inception. Later vintages use the prior 18 months for local liquidity conditions.
        offset=(2026*12+m-1)-18
        start="2024-01-01" if m==1 else f"{offset//12:04d}-{offset%12+1:02d}-01"
        subsets=[]
        for block in (training,validation):
            mask=(block[3]>=start)&(block[3]<cutoff)
            subsets.append([a[mask] for a in block])
        monthly[month]=fit_weights(subsets[0],subsets[1],methods)
        monthly[month]["training_start"]=start
        monthly[month]["last_development_quote"]=str(max(max(subsets[0][3]),max(subsets[1][3])))
        pg.update(m,month)
    return {"version":"0.3.0","parent_sha256":fingerprint(parents),"settings":[asdict(m) for m in methods],
            "monthly":monthly,"fit_masks":[0,1],"validation_mask":2,
            "preservation":["prior","local"],"precision_primary":"high","numerics":{"fit":512,"states":512,"surface":2048,"eval":8192,"seed":7841},
            "samples":{"replay":["2026-01-01","2026-12-01"],"new_regular":["2026-12-01","2026-12-11"],
                       "new_after_hours":["2026-01-01","2026-12-01"]},"bootstrap":{"seed":30127,"block":5,"short_sample_block":2,"repeats":5000}}


def vintage(chosen,date):
    months=sorted(chosen["monthly"])
    key=max((x for x in months if x<=date[:7]),default=months[0])
    return chosen["monthly"][key]
