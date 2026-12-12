"""Independent quantitative checks for the native CPU or CUDA path."""
import math
from dataclasses import replace

import numpy as np
from scipy.integrate import quad
from scipy.special import ndtr, roots_hermitenorm

from .engine import Engine,HestonNandi,Risk


def hn_fourier(p,h,k,steps):
    g=p.gamma+p.equity_premium
    def mgf(u):
        a,b=0j,0j
        for _ in range(steps):
            den=1-2*p.alpha*b
            a=a+p.omega*b-.5*np.log(den)
            b=-u/2+b*(p.beta+p.alpha*g*g)+(u-2*p.alpha*b*g)**2/(2*den)
        return np.exp(a+b*h)
    def tail(shift):
        def f(t): return (np.exp(-1j*t*math.log(k))*mgf(shift+1j*t)/(1j*t)).real
        return .5+quad(f,0,1600,epsabs=2e-10,limit=200)[0]/math.pi
    return k*(1-tail(0))-(1-tail(1))


def black(f,k,sd):
    z=np.log(f/k)/sd+.5*sd
    return k*ndtr(sd-z)-f*ndtr(-z)


def verify(engine,verbose=True):
    p=HestonNandi(.0000012,.82,.000010,70.,2.0)
    h=.00022
    k=np.array([.94,.98,1.,1.02,1.06])
    def price(r,steps,**kwargs):
        return engine.price(p,r,next_variance=h,forward=1.,strikes=k,steps=steps,**kwargs)
    risk=Risk(.20,.72,.98,.12,.04,.13,2.3,1.8)
    flat=price(Risk(),1)
    np.testing.assert_allclose(flat,black(1.,k,math.sqrt(h)),atol=2e-14)
    np.testing.assert_allclose(engine.implied_sd(k,flat),math.sqrt(h),atol=3e-11)
    # Analytical probability mixture and martingale drift, independent of the native kernel.
    prob,d,s=risk.stress_probability,risk.stress_shift,risk.stress_scale
    weights=np.array([1-prob,prob])
    means=np.array([0.,-d]); scales=np.array([1.,s])
    mean=weights@means
    denom=math.sqrt(weights@(scales**2+(means-mean)**2))
    vol=math.sqrt(h*math.exp(risk.level))
    sd=vol*scales/denom
    forwards=np.exp(vol*(means-mean)/denom+.5*sd**2)
    forwards/=weights@forwards
    ref=weights@black(forwards[:,None],k,sd[:,None])
    np.testing.assert_allclose(price(risk,1),ref,atol=2e-14)
    assert np.ptp(engine.implied_sd(k,ref))>.001
    np.testing.assert_allclose(price(risk,1,side="call")-ref,1.-k,atol=3e-14)
    multi=price(Risk(),4,paths=8192)
    exact=np.array([hn_fourier(p,h,strike,4) for strike in k])
    np.testing.assert_allclose(multi,exact,atol=4e-5,rtol=0.)
    # Direct product Gauss-Hermite integration of the HT theorem for two sessions.
    z,w=roots_hermitenorm(32)
    w=w/math.sqrt(2*math.pi)
    ht=Risk(.20,.88,fast_noise=.18)
    fast=.16
    eta=math.exp(ht.level+fast)
    v=eta*h
    logf=-.5*v+math.sqrt(v)*z
    eta_next=np.exp(ht.level+ht.fast_persistence*fast+ht.fast_noise*z)
    gn=(p.gamma+p.equity_premium-.5)/eta+.5
    # hQ(next) = eta_new * [omega + beta*hQ/eta + alpha*eta*(zQ-gn*sqrt(hQ))^2]
    physical_next=p.omega+p.beta*v/eta+p.alpha*eta*(z-gn*math.sqrt(v))**2
    std=np.sqrt(physical_next[:,None]*eta_next[None,:])
    exact_ht=np.array([w@black(np.exp(logf)[:,None],strike,std)@w for strike in k])
    sim_ht=price(ht,2,fast=fast,paths=8192)
    np.testing.assert_allclose(sim_ht,exact_ht,atol=1.8e-5,rtol=0.)
    deep_calls = engine.price(p,risk,next_variance=h,forward=1.,strikes=[3.,10.],steps=5,paths=64,side="call")
    assert np.all(deep_calls>=0.)
    mixture=price(risk,5,paths=4096)
    assert np.all(np.diff(mixture)>=0) and np.all(np.diff(np.diff(mixture)/np.diff(k))>=-1e-10)
    xs=np.array([.02,-.03,.01])
    hist=engine.variance_path(p,h,xs)
    check=h
    for i,ret in enumerate(xs):
        shock=(ret-(p.equity_premium-.5)*check)/math.sqrt(check)
        check=p.omega+p.beta*check+p.alpha*(shock-p.gamma*math.sqrt(check))**2
        np.testing.assert_allclose(hist[i],check,atol=2e-16)
    if engine.gpu:
        with Engine("cpu") as cpu:
            comp=cpu.price(p,risk,next_variance=h,forward=1.,strikes=k,steps=5,paths=4096)
            np.testing.assert_allclose(mixture,comp,rtol=3e-11,atol=3e-13)
    info={"HN_fourier_max_abs_per_unit_forward":float(np.max(abs(multi-exact))),
          "HT_two_step_quadrature_max_abs_per_unit_forward":float(np.max(abs(sim_ht-exact_ht))),
          "mixture_exact_one_step_max_abs_per_unit_forward":float(np.max(abs(price(risk,1)-ref))),
          "backend":engine.name}
    if verbose: print("Numerical checks passed.",info)
    return info
