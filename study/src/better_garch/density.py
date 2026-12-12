"""Bid-ask aware fitting of a terminal risk-neutral distribution."""
from dataclasses import dataclass,replace
from itertools import product

import numpy as np
from scipy.linalg import cho_factor,cho_solve
from scipy.interpolate import BSpline
from scipy.special import ndtri

from .engine import array


def strike_grid(chain):
    # This grid is determined before the requested strikes are supplied.
    regular=np.arange(np.ceil(.922*chain.forward/25)*25,1.015*chain.forward,25)/chain.forward
    g=np.r_[0.,.40,.55,.65,.74,.80,.84,.86,np.arange(.87,.92,.003),
            np.arange(.92,1.021,.00135),np.arange(1.022,1.073,.003),1.09,1.12,1.16,1.24,1.4,1.8,3.,regular,
            chain.anchors.strike/chain.forward,chain.wide.strike/chain.forward,chain.parity.strike/chain.forward]
    return array(np.unique(np.round(g,11)))


@dataclass(frozen=True)
class Settings:
    anchors: str
    space: str
    scale: float
    spread_power: float
    regularizer: str = "hull"
    guide: str = "native"


def settings():
    base=[Settings(s,"density",v,p) for s,v,p in product(
          ("anchors","wide","parity"),(.25,1.,3.,8.,20.),(.5,1.))]
    base += [Settings(s,"density",v,1.,"positive") for s,v in product(("wide","parity"),(1.,3.,8.))]
    base += [Settings(s,"local",v,p) for s,v,p in product(("anchors","wide","parity"),(1.,2.,4.,8.),(.5,1.))]
    base += [Settings(src,space,length,noise,"gp") for src,space,length,noise in product(
             ("wide","parity"),("logiv","scale","digital"),(.28,.70,1.6),(.35,1.,3.))]
    base += [Settings(src,coordinate,rank,noise,"basis") for src,coordinate,rank,noise in product(
             ("wide","parity"),("return_basis","cdf_basis"),(5,9,15),(.6,2.5,8.))]
    return base+[replace(rule,guide="adapted") for rule in base]+[Settings("wide","prior",1.,1.,"direct",k) for k in ("native","adapted")]


def make_prior(engine,params,chain,grid,paths,seed):
    raw=engine.martingale_put(params,chain.steps,grid[1:-1],paths,seed)
    return engine.convex_put(grid,np.r_[0.,raw,grid[-1]-1.])


def priced_mass(grid,weights):
    return np.cumsum(weights)*grid-np.cumsum(weights*grid)


def _positive(design,prob,target,noise):
    """Dual active-set Newton for nonnegative probabilities, unit mass and unit mean."""
    n=len(target)
    theta=np.zeros(n)
    diag=np.diag_indices(n)
    eps=1.e-13
    def objective(t):
        tilt=np.maximum(1+t@design,0.)
        return .5*(prob@(tilt*tilt)+noise@(t*t))-t@target
    for _ in range(24):
        linear=1.+theta@design
        active=linear>0
        weight=prob*np.maximum(linear,0.)
        grad=design@weight+theta*noise-target
        if max(abs(grad))<2.e-10:
            return weight
        mat=(design*(prob*active))@design.T
        mat[diag]+=noise+eps
        step=cho_solve(cho_factor(mat,check_finite=False),grad,check_finite=False)
        old=objective(theta)
        desc=grad@step
        t=1.
        while t>1.e-7 and objective(theta-t*step)>old-1.e-4*t*desc+1.e-15:
            t*=.5
        theta-=t*step
    weight=prob*np.maximum(1+theta@design,0.)
    if max(abs(design[-2:]@weight-target[-2:]))<1.e-7:
        return weight
    return None


class DensitySlice:
    def __init__(self,engine,chain,grid,prior):
        self.engine,self.chain,self.grid,self.prior=engine,chain,grid,prior
        self.fd=chain.forward*chain.discount
        self.forward=chain.forward
        self.full_grid=grid
        mass=np.maximum(np.diff(np.r_[0.,np.diff(prior)/np.diff(grid),1.]),0.)
        mass/=sum(mass)
        self.mass=mass
        self.sd=np.sqrt(max(1.e-9,mass@((grid-1.)**2)))
        self.systems={}
        self.gps={}
        self.bases={}

    def _system(self,source):
        if source in self.systems:return self.systems[source]
        obs=getattr(self.chain,source)
        k=array(obs.strike/self.chain.forward)
        y=obs.mid/self.fd
        spread=(obs.ask-obs.bid)/self.fd
        q=self.mass
        x=self.grid
        A=np.maximum(k[:,None]-x,0.)
        mean=A@q
        z=x-1.
        B=A-mean[:,None]-((A@(q*z))/self.sd**2)[:,None]*z
        kernel=(B*q)@B.T
        self.systems[source]=(k,y,spread,mean,B,kernel,A)
        return self.systems[source]

    def _gaussian_process(self,spec,k,y,s,mean):
        key=(spec.anchors,spec.space,spec.scale)
        if key not in self.gps:
            g=self.grid
            slopes=np.diff(self.prior)/np.diff(g)
            slopes=np.interp(g,(g[1:]+g[:-1])/2,slopes)
            if spec.space=="digital":
                coord=ndtri(np.clip(slopes,.00005,.99995))
            else:
                coord=np.log(np.maximum(g,.001))/self.sd
            at=np.interp(k,g,coord)
            def corr(aa,bb):
                d=np.sqrt(3)*abs(aa[:,None]-bb)/spec.scale
                return (1.+d)*np.exp(-d)
            cross=corr(coord,at)
            kernel=corr(at,at)
            if spec.space=="logiv":
                base=self.engine.implied_sd(g[1:-1],self.prior[1:-1])
                valid=np.isfinite(base) & (self.prior[1:-1]>np.maximum(g[1:-1]-1,0.)+1.e-9)
                if valid.any():
                    base=np.interp(g,g[1:-1][valid],base[valid])
                else:base=np.full(len(g),self.sd)
                local=np.interp(k,g,base)
                obs_sd=self.engine.implied_sd(k,y)
                residual=np.log(np.where(np.isfinite(obs_sd),obs_sd,local)/local)
                d1=-np.log(k)/local+.5*local
                sensitivity=np.maximum(local*np.exp(-.5*d1*d1)/np.sqrt(2*np.pi),1.e-7)
                loading=base
            else:
                loading=np.maximum(self.prior-(g-1.)*slopes,1.e-8)
                sensitivity=np.interp(k,g,loading)
                residual=(y-mean)/sensitivity
            self.gps[key]=kernel,cross,loading,sensitivity,residual
        kernel,cross,loading,sensitivity,residual=self.gps[key]
        floor=max(.6/self.fd,.000018)
        noise=spec.spread_power*np.hypot(.5*s,floor)/(.25*sensitivity)
        mat=kernel.copy()
        mat[np.diag_indices_from(mat)]+=noise**2+1.e-11
        shock=cross@cho_solve(cho_factor(mat,check_finite=False),residual,check_finite=False)
        if spec.space=="logiv":
            price=self.engine.black_put(self.grid[1:-1],np.clip(loading[1:-1]*np.exp(np.clip(shock[1:-1],-3.,3.)),.00001,1.))
            raw=np.r_[0.,price,self.grid[-1]-1.]
        else:raw=self.prior+loading*shock
        return self.engine.convex_put(self.grid,raw)

    def _basis_fit(self,spec,k,y,s,mean,A):
        key=(spec.space,spec.scale)
        if key not in self.bases:
            q,g=self.mass,self.grid
            z=(g-1.)/self.sd if spec.space=="return_basis" else ndtri(np.clip(np.cumsum(q)-.5*q,1.e-7,1.-1.e-7))
            knots=np.linspace(-4.5,3.5,int(spec.scale))
            t=np.r_[np.repeat(knots[0],3),knots,np.repeat(knots[-1],3)]
            basis=BSpline.design_matrix(np.clip(z,knots[0],knots[-1]),t,3).toarray()
            basis-=q@basis
            basis-=((g-1.)/self.sd)[:,None]*((q*(g-1.)/self.sd)@basis)
            # Whiten the density perturbations in the risk-neutral L2 norm.
            gram=(basis.T*q)@basis
            val,vectors=np.linalg.eigh(gram)
            keep=val>max(val.max()*1.e-8,1.e-12)
            self.bases[key]=(basis@vectors[:,keep])/np.sqrt(val[keep])
        features=self.bases[key]
        loading=A@(self.mass[:,None]*features)
        floor=max(.6/self.fd,.000018)
        noise=spec.spread_power*np.hypot(.5*s,floor)
        b=loading/noise[:,None]
        co=cho_solve(cho_factor(np.eye(b.shape[1])+b.T@b,check_finite=False),
                     b.T@((y-mean)/noise),check_finite=False)
        raw=priced_mass(self.grid,self.mass*(1.+features@co))
        return self.engine.convex_put(self.grid,raw)

    def curve(self,spec):
        if spec.space=="prior":return self.prior
        k,y,s,mean,B,kernel,A=self._system(spec.anchors)
        if len(k)<2:return self.prior.copy()
        g=self.grid
        floor=max(.6/self.fd,.000018)
        if spec.regularizer=="basis":
            return self._basis_fit(spec,k,y,s,mean,A)
        if spec.regularizer=="gp":
            return self._gaussian_process(spec,k,y,s,mean)
        if spec.space=="density":
            typical=max(np.median(s),2*floor)
            noise=spec.scale*np.hypot(.5*typical**(1-spec.spread_power)*s**spec.spread_power,floor)
            cov=kernel.copy()
            cov[np.diag_indices_from(cov)]+=noise*noise
            coeff=cho_solve(cho_factor(cov,check_finite=False),y-mean,check_finite=False)
            w=self.mass*(1.+coeff@B)
            if spec.regularizer=="positive" and np.min(w)<-1.e-12:
                D=np.vstack((A/self.sd,np.ones(len(g)),(g-1.)/self.sd))
                wpos=_positive(D,self.mass,np.r_[y/self.sd,1.,0.],np.r_[(noise/self.sd)**2,0.,0.])
                if wpos is not None:w=wpos
            raw=priced_mass(g,w)
        else:
            # Local linear regression of put-price residuals around the structural prior.
            diff=k[None,:]-g[:,None]
            base_width=max(np.median(np.diff(k)),.00065)
            width=spec.scale*base_width
            dx=diff/width
            weight=np.exp(-.5*np.minimum(dx*dx,140.))/np.hypot(s,floor)**spec.spread_power
            a=weight.sum(axis=1)
            b=(weight*dx).sum(axis=1)
            cc=(weight*dx*dx).sum(axis=1)+.03*a
            e=y-mean
            rhs=weight@e
            den=a*cc-b*b
            z=np.divide(cc*rhs-b*((weight*dx)@e),den,out=np.zeros_like(g),where=den>1.e-20)
            distance=np.maximum.reduce((np.zeros_like(g),k[0]-g,g-k[-1]))
            raw=self.prior+z*np.exp(-distance/max(2*width,.006))
        return self.engine.convex_put(g,raw)

    def points(self,curve,strikes):
        k=array(np.atleast_1d(strikes))/self.chain.forward
        if k.ndim!=1 or not np.isfinite(k).all() or np.any(k<=0):
            raise ValueError("Expected positive finite strikes")
        return self.fd*np.where(k>=self.grid[-1],k-1.,np.interp(k,self.grid,curve))

    def price_curve(self,curve,strikes):
        return self.points(curve,strikes)
