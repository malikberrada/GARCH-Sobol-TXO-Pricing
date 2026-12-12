"""Trust-region improvement of the finite-quadrature parametric closing fit."""
import numpy as np
from .engine import array


def moved(a,x):
    out=a.copy()
    gaussian=a[13]==0.
    if gaussian and a[9]==0. and a[11]==0.:
        out[5]=a[5]*np.exp(x[0])
    else:out[7]=a[7]+x[0]
    if gaussian:
        out[3]=a[3]*np.exp(x[1])
        out[2]=a[2]*np.exp(x[2])
    else:
        out[14]=a[14]*np.exp(x[1])
        out[13]=np.clip(a[13]*np.exp(x[2]),.004,.35)
    return out


def closing_adjustment(engine,a,c,num):
    obs=c.visible
    if len(obs)<3:return np.zeros(3)
    ids=np.unique(np.linspace(0,len(obs)-1,min(19,len(obs))).round().astype(int))
    k=array(obs.strike[ids]/c.forward);fd=c.forward*c.discount
    m=obs.mid[ids]/fd
    paths=min(num["eval_paths"],4*num["fit_paths"])
    def error(x):
        return engine._price(moved(a,x),c.steps,k,paths,num["seed"])-m
    x=np.zeros(3);e=error(x)
    floor=max(.6/fd,.15*np.median((obs.ask[ids]-obs.bid[ids])/fd))
    ridge=max(.035*(e@e),len(k)*floor**2,1.e-14)*np.array([.6,1.,1.])
    eps=np.array([.035,.08,.12])
    active=1 if len(ids)<5 or (a[13]==0. and c.steps==1) else 3
    for _ in range(2):
        jac=[]
        for j in range(active):
            dx=np.zeros(3);dx[j]=eps[j]
            jac.append((error(x+dx)-error(x-dx))/(2*eps[j]))
        jac=np.stack(jac,axis=1)
        step=np.linalg.solve(jac.T@jac+np.diag(ridge[:active]),-jac.T@e-ridge[:active]*x[:active])
        step=np.clip(step,-.40,.40)
        if np.max(abs(step))<.0002:break
        loss=e@e+ridge@(x*x)
        best=x;best_e=e
        for scale in (1.,.5,.25):
            proposal=x.copy()
            proposal[:active]=np.clip(x[:active]+scale*step,-.75,.75)
            er=error(proposal);value=er@er+ridge@(proposal*proposal)
            if value<loss:
                best=proposal;best_e=er;loss=value
        if best is x:break
        x,e=best,best_e
    return x
