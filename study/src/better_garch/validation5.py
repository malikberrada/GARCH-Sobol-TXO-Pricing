"""Independent conditional quadrature and finite-grid identities for the new rule."""
import numpy as np
from scipy.special import roots_hermitenorm
from .checks import black
from .component_api import collapse
from .convergence import scenarios
from .engine import array
from .stratified import Stratified, stratified_grid


def mass(t,n,p,seed=291):
    forced=stratified_grid(t,n,seed)[:,2::3][:,:min(t-1,4)]
    if not (np.abs(forced)>1).all():raise ValueError('Expected forced branches')
    return float(np.mean(np.prod(abs(forced)*np.where(forced<0,p,1.-p),axis=1)))


def gauss2(a,k,order=64):
    # Direct integration of the first shock and the risk multiplier.
    # Last innovation integrated under both Gaussian components analytically.
    z,w=roots_hermitenorm(order)
    w/=np.sqrt(2*np.pi)
    p,d,s=a[13:16]
    weights=np.array([1.-p,p])
    scale=np.sqrt(1.-p+p*s*s+p*(1.-p)*d*d)
    mu=np.array([p*d,-(1.-p)*d])/scale
    sd=np.array([1.,s])/scale
    def mgf(r):
        return sum(x*np.exp(m*r+.5*(v*r)**2) for x,m,v in zip(weights,mu,sd))
    h=a[5]
    start=np.sqrt(h*np.exp(a[6]+a[7]))
    total=np.zeros(len(k))
    for x,m,v in zip(weights,mu,sd):
        ret=start*(m+v*z)-np.log(mgf(start))
        eps=ret/np.sqrt(h)-(a[4]-.5)*np.sqrt(h)
        def update(u,b):
            return b*(a[0]+a[2]*(eps-a[3]*np.sqrt(u))**2)+(1.-b*(1.-a[1]))*u
        h1=(1.-a[20])*update(a[16],a[18])+a[20]*update(a[17],a[19])
        root=np.sqrt(h1[:,None]*np.exp(a[6]+a[9]*a[7]+a[11]*z)[None,:])
        adj=np.exp(ret)[:,None]/mgf(root)
        for y,m1,v1 in zip(weights,mu,sd):
            f=adj*np.exp(root*m1+.5*(v1*root)**2)
            total+=x*y*np.array([w@black(f,r,v1*root)@w for r in k])
    return total


def check5(backend='cpu'):
    err=max(abs(mass(t,n,p)-1.) for t in (2,3,4,5,10)
            for n in (16,128,512,8192) for p in (.003,.035,.15,.5,.95))
    if err>1.e-12:raise ValueError('Stratum weights')
    k=array([.93,.97,.99,1.,1.02])
    quad=0.;nested=0.;gpu_delta=0.;gh_delta=0.
    with Stratified(backend) as engine,Stratified('cpu') as cpu:
        for label,t,a in scenarios():
            if t==2:
                ref=gauss2(a,k,96)
                gh_delta=max(gh_delta,max(abs(ref-gauss2(a,k,64))))
                estimate=np.mean([engine._price(a,2,k,32768,seed) for seed in (131,491,1373,9173)],axis=0)
                quad=max(quad,max(abs(ref-estimate)))
                if a[16]==a[17]:
                    for h in (1,2):
                        diff=engine._price(a,h,k,2048,7)-engine._price(collapse(a),h,k,2048,7)
                        nested=max(nested,max(abs(diff)))
            if engine.gpu:
                for v in [a,collapse(a)]:
                    diff=engine._price(v,t,k,4096,313)-cpu._price(v,t,k,4096,313)
                    gpu_delta=max(gpu_delta,max(abs(diff)))
        if quad>5.e-6 or gh_delta>1.e-6 or nested>1.e-12 or gpu_delta>1.e-10:
            raise AssertionError((quad,gh_delta,nested,gpu_delta))
        return dict(backend=engine.name,stratum_mass_error=err,
             gauss_hermite_64_vs_96=gh_delta,price_vs_gauss_hermite=quad,
             nested_up_to_two=nested,cuda_vs_cpu=gpu_delta if engine.gpu else None)
