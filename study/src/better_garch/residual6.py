"""One convex combination of quote and residual interpolators, common to all models."""
from pathlib import Path
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor,as_completed
from multiprocessing import get_context
import numpy as np
from scipy.linalg import cho_factor,cho_solve
from threadpoolctl import threadpool_limits
from .engine import Engine,array
from .curves6 import BASE,knots,books
from .market import observations
from .progress import Progress
from .books import ROOT

def common_bank(e,c,g,priors):
    # Values and spreads are in index points. No test data enter this function.
    fd=c.discount*c.forward
    M=len(priors)
    guide=np.asarray(priors)*fd
    results=[];names=[]
    def project(y):
        return e.convex_put(g,array(y/fd))*fd
    def add(key,x):
        if x.ndim==1:mat=np.tile(project(x),(M,1))
        else:mat=np.array([project(y) for y in x])
        results.append(mat);names.append(key)
    def black(sd):
        return fd*np.r_[0.,e.black_put(g[1:-1],np.clip(sd[1:-1],.0002,.5)),2.]
    add('parametric',guide)
    for source in ('wide','parity','anchors'):
        obs=getattr(c,source)
        k=array(obs.strike/c.forward)
        mid=obs.mid
        s=obs.ask-obs.bid
        if len(k)<3:
            # Same deterministic fall-back for every model.
            obs=c.parity if len(c.parity)>=3 else c.wide
            k=array(obs.strike/c.forward);mid=obs.mid;s=obs.ask-obs.bid
        if len(k)<3:
            k=array([.95,.98,1.,1.02]);s=np.ones(4)*10.
            mid=e.black_put(k,np.full(4,.012*np.sqrt(c.steps)))*fd
        iv=e.implied_sd(k,mid/fd)
        valid=(iv>1e-5)&(iv<1.)&np.isfinite(iv)
        if not valid.any():iv=np.full(len(k),.012*np.sqrt(c.steps))
        else:iv=np.interp(k,k[valid],iv[valid])
        vega=fd*np.exp(-.5*(-np.log(k)/iv+iv*.5)**2)/np.sqrt(2.*np.pi)
        vega=np.maximum(vega,5.)
        noise=np.hypot(s,.85)
        step=max(np.median(np.diff(k)),.0006)
        atm=np.interp(1.,k,iv)
        anchor=np.stack([np.interp(k,g,v) for v in guide])
        diff=mid[None,:]-anchor
        # A robust IV estimate from the central region, independent of the structural model.
        raw=np.interp(g,k,iv)
        add(source+'_flat_iv',black(raw))
        for width in (1.35,3.,6.):
            h=width*step
            u=(k[None,:]-g[:,None])/h
            w=np.exp(-.5*np.minimum(u*u,100.))
            for power in (.65,1.7):
                label=f'{source}_l{width}_{power}'
                def local(weights,values):
                    a=weights.sum(axis=1)
                    b=(weights*u).sum(axis=1)
                    d=(weights*u*u).sum(axis=1)+a*.015
                    kernel=weights*(d[:,None]-b[:,None]*u)/np.maximum((a*d-b*b)[:,None],1.e-110)
                    return values@kernel.T
                w0=w/noise**power
                z=local(w0*vega**power,iv)
                v=np.clip(z,.50*raw,1.5*raw)
                damp=np.exp(-np.maximum(np.maximum(k[0]-g,g-k[-1]),0.)/max(.002,h))
                add(label+'_iv',black(raw+(v-raw)*damp))
                z=local(w0,diff)
                add(label+'_price',guide+z*damp)
                z=local(w0*vega**power,diff/vega)
                b=np.clip(g,1.e-6,5.)
                load=fd*np.exp(-.5*(-np.log(b)/raw+raw*.5)**2)/np.sqrt(2.*np.pi)
                add(label+'_vega',guide+z*load*damp)
        # Integrated Brownian motion kernel on the strike axis, plus a diffuse affine trend.
        # Posterior mean over each strike, sharing all design matrices across the models.
        X=np.maximum((k-.84)/step,0.)
        Z=np.maximum((g-.84)/step,0.)
        def kern(x,y):
            a=x[:,None];b=y[None,:];m=np.minimum(a,b)
            return m*m*(3.*np.maximum(a,b)-m)/6.+500.+20.*a*b
        K=kern(X,X);U=kern(Z,X)
        for scale in (.05,.20,.7,2.5):
            for power in (.55,1.):
                w=np.maximum(noise,1.)**power
                label=f'{source}_k{scale}_{power}'
                ref=max(.15,fd*step**2/(max(.003,atm)*2.5))
                adjust=np.clip(vega/(.4*fd),.02,1.)
                add_noise=(w/(scale*ref*adjust))**2
                co=cho_solve(cho_factor(K+np.diag(add_noise),check_finite=False),iv-atm,check_finite=False)
                pred=np.clip(atm+U@co,.5*raw,1.55*raw)
                add(label+'_iv',black(pred))
                co=cho_solve(cho_factor(K+np.diag((w/(scale*ref))**2),check_finite=False),diff.T,check_finite=False)
                distance=np.maximum(np.maximum(k[0]-g,g-k[-1]),0.)
                add(label+'_res',guide+(U@co).T*np.exp(-distance/max(.008,step*4)))
    return np.stack(results,axis=2).transpose(1,0,2),names

def evaluate_bank(e,c,priors):
    g=knots(c)
    out,n=common_bank(e,replace(c,targets=observations([])),g,priors)
    q=c.targets.strike/c.forward
    j=np.searchsorted(g,q).clip(1,len(g)-1)
    w=((q-g[j-1])/(g[j]-g[j-1]))[:,None,None]
    return (1-w)*out[j-1]+w*out[j],n

def build_one(job):
    mask,guide,out,quiet,root,start,stop,models=job
    tag=str(mask) if mask is not None else 'test'
    files=[np.load(Path(guide)/(tag+'_'+n+'.npz')) for n in models]
    with threadpool_limits(1),Engine('cpu') as e:
        m,cs,_=books(e,mask,root,start,stop)
        pg=Progress('Common smile | '+tag,len(cs),not quiet,'books')
        rows=[];prices=[]
        for i,c in enumerate(cs,1):
            key=c.day+'_'+c.series
            prior=np.array([f[key] for f in files])
            vals,names=evaluate_bank(e,c,prior)
            prices.append(vals)
            rows.extend([c.day,c.series,c.steps,int(k),b,a,c.forward,c.discount] for k,b,a in zip(c.targets.strike,c.targets.bid,c.targets.ask))
            pg.update(i,c.day)
    for f in files:f.close()
    v=np.concatenate(prices)
    if not np.isfinite(v).all():raise FloatingPointError('Invalid candidate')
    np.savez(Path(out)/(tag+'.npz'),meta=np.array(rows),prices=v,names=names,models=models)
    return tag

def make_bank(guide,out,workers=5,quiet=False,root=ROOT,masks=(0,1,2,3,None),start=None,stop=None,models=BASE):
    Path(out).mkdir(exist_ok=True,parents=True)
    jobs=[(mask,guide,out,quiet,root,start,stop,models) for mask in masks]
    if workers==1:
        for j in jobs:build_one(j)
    else:
        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as p:
            for f in as_completed([p.submit(build_one,j) for j in jobs]):f.result()

def read_bank(path,numbers):
    prices=[];meta=[]
    for n in numbers:
        with np.load(Path(path)/(str(n)+'.npz')) as z:
            prices.append(z['prices']);meta.append(z['meta'])
            if len(meta)>1 and (not np.array_equal(z['names'],names) or not np.array_equal(z['models'],models)):raise ValueError('Schema mismatch')
            names=z['names'];models=z['models']
    return np.concatenate(meta),np.concatenate(prices),names,models
