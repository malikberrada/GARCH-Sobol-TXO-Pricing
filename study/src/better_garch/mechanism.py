"""Two-by-two swap of the variance transition and local risk estimates."""
from dataclasses import replace
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.special import roots_hermitenorm
from threadpoolctl import threadpool_limits
from .accuracy import frozen
from .acquire import write_csv
from .books import ROOT
from .checks import black
from .cli import save
from .component_api import collapse, load_components, raw_price
from .components import VarianceComponents,component_states
from .convergence import write_table
from .engine import array
from .experiment import inputs
from .market import observations
from .progress import Progress
from .robust import BLOCKS,BOOT,RNG
from .stratified import Stratified
from .surface_api import PRECISION
from .tails import local_with_scale


@lru_cache(maxsize=3)
def nodes(order):
    z,w=roots_hermitenorm(order)
    return z,w/np.sqrt(2*np.pi)


def certificate2(a,k,order=64):
    """Numerical quadrature of a two-step bound, per unit of discounted forward."""
    z,w=nodes(order)
    p,d,s=a[13:16]
    scale=np.sqrt(1.-p+p*s*s+p*(1.-p)*d*d)
    mu=np.array([p*d,-(1.-p)*d])/scale
    sd=np.array([1.,s])/scale
    mix=list(zip((1-p,p),mu,sd))
    def mgf(r):
        return sum(x*np.exp(m*r+.5*(v*r)**2) for x,m,v in mix)
    h=a[5];u=a[20];rho=a[1]+a[2]*a[3]**2
    q=(1-u)*a[18]+u*a[19]
    A=(1-u)*a[18]*(a[16]-h)+u*a[19]*(a[17]-h)
    B=(1-u)*a[18]*(np.sqrt(a[16])-np.sqrt(h))+u*a[19]*(np.sqrt(a[17])-np.sqrt(h))
    start=np.sqrt(h*np.exp(a[6]+a[7]))
    multiple=np.exp(.5*(a[6]+a[9]*a[7]+a[11]*z))
    total=np.zeros((2,len(k)));bound=0.;residual=0.
    for x,m,v in mix:
        ret=start*(m+v*z)-np.log(mgf(start))
        eps=ret/np.sqrt(h)-(a[4]-.5)*np.sqrt(h)
        def update(level,b):
            return b*(a[0]+a[2]*(eps-a[3]*np.sqrt(level))**2)+(1.-b*(1.-a[1]))*level
        hf=(1.-u)*update(a[16],a[18])+u*update(a[17],a[19])
        hc=update(h,q)
        residual=max(residual,np.max(abs(hf-hc+(1.-rho)*A+2*a[2]*a[3]*eps*B)))
        t1,t0=(np.sqrt(val[:,None])*multiple[None,:] for val in (hf,hc))
        def spread(t):return abs(mu[0]-mu[1]+t*(sd[0]**2-sd[1]**2))
        upper=np.sqrt(max(sd)**2+.25*np.maximum(spread(t0),spread(t1))**2)
        bound+=.5*x*(w@(np.exp(ret)[:,None]*abs(t1-t0)*upper)@w)
        for j,root in enumerate((t0,t1)):
            adj=np.exp(ret)[:,None]/mgf(root)
            for y,m1,v1 in mix:
                f=adj*np.exp(root*m1+.5*(v1*root)**2)
                total[j]+=x*y*np.array([w@black(f,r,v1*root)@w for r in k])
    diff=np.max(abs(total[1]-total[0]))
    if diff>bound+1.e-12 or residual>1.e-12:raise AssertionError('Two-step identity or bound')
    return float(bound),float(diff),float(residual)


def split(x):
    cc,tc,ct,tt=np.moveaxis(x,-1,0)
    den=cc+np.sqrt(cc*tt)
    dynamics=50*((cc-tc)+(ct-tt))/den
    risk=50*((cc-ct)+(tc-tt))/den
    return np.stack((dynamics,risk,100*(cc-tt)/den),axis=-1)


def explain(rows,out,quiet):
    days,idx=np.unique([r[0] for r in rows],return_inverse=True)
    steps=np.array([r[2] for r in rows])
    loss=np.array([[(v-.5*(r[4]+r[5]))**2 for v in r[6:]] for r in rows])
    groups={'1-5':steps>0,'1':steps==1,'2':steps==2,'3-5':steps>2}
    sums=np.zeros((len(days),len(groups),4))
    for i,mask in enumerate(groups.values()):np.add.at(sums[:,i],idx[mask],loss[mask])
    point=split(sums.sum(axis=0))
    np.testing.assert_allclose(point[:,0]+point[:,1],point[:,2],atol=1e-11)
    ci=[];n=len(days)
    progress=Progress('Bootstrap of matched transition and risk swaps',len(BLOCKS),not quiet,'blocks')
    for ix,b in enumerate(BLOCKS):
        rng=np.random.default_rng(RNG+b)
        ix0=rng.integers(0,n,(BOOT,(n+b-1)//b))
        whole,tail=divmod(n,b)
        def windows(k):return sum(np.roll(sums,-j,axis=0) for j in range(k))
        ss=windows(b)[ix0[:,:whole]].sum(axis=1)
        if tail:ss+=windows(tail)[ix0[:,-1]]
        if np.min(ss)<=0:raise ValueError('No eligible observations for a bootstrap cell')
        rep=split(ss);se=rep.std(axis=0,ddof=1)
        z=abs(rep-point)/np.where(se>1.e-10,se,np.inf)
        critical=np.quantile(z.max(axis=(1,2)),.95,method='higher')
        for g,(h,mask) in enumerate(groups.items()):
            for j,kind in enumerate(('transition','refit','total')):
                lo,hi=point[g,j]+np.array([-1.,1.])*critical*se[g,j]
                if se[g,j]<=1.e-10:lo,hi=min(0.,lo),max(0.,hi)
                ci.append(dict(horizon=h,component=kind,block=b,quotes=int(mask.sum()),
                     dates=len(np.unique(idx[mask])),gain_pp=point[g,j],lo_sim=lo,hi_sim=hi,
                     critical=critical,draws=BOOT))
        progress.update(ix+1,str(b))
    write_table(out/'decomposition.csv',ci)
    return ci[:12]


def mechanism(out,backend='cpu',quiet=False,root=ROOT,scope='primary'):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    parent=frozen();control=load_components();num=PRECISION['high']
    spec=VarianceComponents(**control['chosen'])
    rows=[];bounds=[]
    with threadpool_limits(1),Stratified(backend) as engine:
        market,groups,stop=inputs(engine,root,scope)
        hist=dict(component_states(engine,market,spec,num['state_paths'],num['seed'],end=stop))
        bar=Progress('Swap transition and fitted risk parameters',len(groups),not quiet,'books')
        for i,((asof,day,series),items) in enumerate(sorted(groups.items()),1):
            if asof!=day or len(items)!=1:raise ValueError('Only regular puts')
            c=items[0][1];k=array(c.targets.strike/c.forward)
            v=replace(c,targets=observations([]))
            a=hist[day]
            def calibrate(base,name):
                return local_with_scale(engine,v,base,name,num,parent,control,1.5)[0]
            cc=calibrate(collapse(a),'Collapsed')
            tt=calibrate(a,'TwoSpeed')
            tc=a.copy();tc[6:16]=cc[6:16]
            ct=collapse(tt)
            np.testing.assert_allclose(collapse(tc),cc,rtol=1.e-14,atol=1.e-14)
            prices=np.stack([raw_price(engine,v,x,num,k) for x in (cc,tc,ct,tt)],axis=1)
            if c.steps==1:np.testing.assert_allclose(prices[:,1:],np.repeat(prices[:,:1],3,axis=1),atol=1.e-8)
            for strike,bid,ask,vals in zip(c.targets.strike,c.targets.bid,c.targets.ask,prices):
                rows.append((day,series,c.steps,int(strike),bid,ask,*vals))
            if c.steps==2:
                for source,x in [('C',tc),('T',tt)]:
                    a0=certificate2(x,k,48);a1=certificate2(x,k,80)
                    fd=c.forward*c.discount
                    bounds.append(dict(date=day,series=series,fit=source,strikes=len(k),
                          upper_points=a1[0]*fd,max_delta_points=a1[1]*fd,
                          identity_residual=a1[2],bound_48_vs_80=abs(a1[0]-a0[0])*fd,
                          price_gap_48_vs_80=abs(a1[1]-a0[1])*fd))
            bar.update(i,day)
    write_csv(out/'swaps.csv.gz',['date','series','steps','strike','bid','ask','CC','TC','CT','TT'],rows)
    if bounds:write_table(out/'bound2.csv',bounds)
    result=explain(rows,out,quiet)
    save(out/'effect.json',result)
    return result
