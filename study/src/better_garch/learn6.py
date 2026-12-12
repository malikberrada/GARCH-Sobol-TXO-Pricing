"""Pooled smile fitting and diagnostics with no permanent test labels."""
from pathlib import Path
import json
import numpy as np
from scipy.optimize import minimize
from .books import ROOT
from .acquire import reserved
from .curves6 import BASE
from .residual6 import read_bank
from .cli import save

def optimize(G,ridge=.008):
    n=len(G)
    A=G/max(1.e-12,np.min(G.diagonal()))+ridge*np.eye(n)
    def objective(w):return w@A@w
    res=minimize(objective,np.full(n,1/n),jac=lambda w:2*A@w,
         bounds=[(0,1)]*n,constraints=[dict(type='eq',fun=lambda w:w.sum()-1,jac=lambda w:np.ones(n))],
         method='SLSQP',options=dict(ftol=1e-11,maxiter=800))
    if not res.success:raise ArithmeticError(res.message)
    w=res.x.clip(min=0.)
    return w/w.sum()

def fit_weights(folder,dest=None):
    meta,values,methods,models=read_bank(folder,range(4))
    if list(models)!=list(BASE) or len(methods)!=106:raise ValueError('Different model universe')
    if np.any(meta[:,0]>='2026') or np.any(meta[:,0]<'2024') or any(reserved(int(k)) for k in meta[:,3]):
        raise ValueError('Permanent strike or out-of-period training data')
    if len({(r[0],r[1],r[3]) for r in meta})!=len(meta):
        raise ValueError('Duplicate validation strike')
    y=meta[:,4:6].astype(float).mean(1);step=meta[:,2].astype(int)
    error=values-y[:,None,None]
    fit={}
    for code,use in [('1',step==1),('2-5',step>=2)]:
        a=error[use].reshape(-1,len(methods))
        w=optimize(a.T@a/len(a))
        fit[code]=dict(quotes=int(sum(use)),rmse_by_model=np.sqrt(np.mean((error[use]@w)**2,axis=0)).tolist(),
                       weights=w.tolist())
    result=dict(models=models.tolist(),methods=methods.tolist(),first=min(meta[:,0]),last=max(meta[:,0]),
          training='only development strikes 2024-25, 4 disjoint masks',ridge=.008,fit=fit)
    if dest:save(Path(dest),result)
    return result

def read_fit():
    return json.loads((ROOT/'fit6.json').read_bytes())

def vector(cfg,steps):
    return np.asarray(cfg['fit']['1' if steps==1 else '2-5']['weights'])
