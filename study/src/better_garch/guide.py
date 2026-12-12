"""Quote-conditioned average of one-speed structural marginals for the smile step."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import minimize, minimize_scalar

from .engine import array
from .density import make_prior

# Each row varies leverage, shock dispersion and tail-event frequency.
# The Gaussian models use the same rows to vary their own variance recursion.
SHAPES = ((1.,1.,1.),(.55,.75,1.),(1.45,.75,1.),(.65,1.7,1.),
          (1.25,1.7,1.),(.8,2.7,.55),(1.,1.7,2.),(.55,1.,2.))
COARSE = array(np.r_[.55,.70,.79,.84,.87,.89,np.arange(.905,1.055,.0025),1.06,1.075,1.10,1.14,1.22,1.38,1.7])


def shape_bank(engine,chain,a,grid,base,paths,seed):
    curves=[base]
    if chain.steps==1 and not a[13]:
        return curves
    def iv(price):
        raw=engine.implied_sd(COARSE,price)
        valid=np.isfinite(raw)&(price>np.maximum(COARSE-1.,0.)+2.e-9)
        if not valid.any():raise FloatingPointError("No resolved near-forward variance")
        return np.interp(COARSE,COARSE[valid],raw[valid])
    base_coarse=iv(engine.martingale_put(a,chain.steps,COARSE,paths,seed))
    on_grid=engine.implied_sd(grid[1:-1],base[1:-1])
    ok=np.isfinite(on_grid)&(base[1:-1]>np.maximum(grid[1:-1]-1.,0.)+2.e-9)
    big=grid[1:-1]
    base_sd=np.interp(big,big[ok],on_grid[ok])
    for lever,disp,freq in SHAPES[1:]:
        par=a.copy()
        if a[13]>0:
            par[13]=np.clip(a[13]*freq,.004,.35)
            par[14]*=lever
            par[15]=np.clip(par[15]*disp,.55,3.5)
        else:
            par[3]*=lever
            par[2]*=disp
            par[11]*=freq
        s=iv(engine.martingale_put(par,chain.steps,COARSE,paths,seed))
        move=PchipInterpolator(COARSE,np.log(s/base_coarse))(np.clip(big,COARSE[0],COARSE[-1]))
        sd=np.clip(base_sd*np.exp(np.clip(move,-2.5,2.5)),1.e-5,1.5)
        adjusted=engine.black_put(big,sd)
        curves.append(engine.convex_put(grid,np.r_[0.,adjusted,2.]))
    return curves


def _scaled_prices(x,q,theta,strikes):
    # Use a log-return scale and restore the forward exactly.
    z=np.maximum(x,1.e-10)**theta
    z/=q@z
    mass=np.r_[0.,np.cumsum(q)];moment=np.r_[0.,np.cumsum(q*z)]
    pos=np.searchsorted(z,strikes,side="right")
    return strikes*mass[pos]-moment[pos]


def fit_guide(engine,chain,grid,curves):
    obs=chain.parity
    k=obs.strike/chain.forward
    keep=(k>=.918)&(k<=1.025)
    if keep.sum()<4:return curves[0]
    k=array(k[keep])
    fd=chain.forward*chain.discount
    y=obs.mid[keep]/fd
    width=(obs.ask[keep]-obs.bid[keep])/fd
    # Dimensionless loss in units of an effective spread; cap individual leverage.
    floor=max(np.median(width)*.55,1./fd,.00004)
    weight=np.clip((floor/np.hypot(width*.5,floor))**.85,.12,1.)
    predictions=[]
    for curve in curves:
        q=np.maximum(np.diff(np.r_[0.,np.diff(curve)/np.diff(grid),1.]),0.)
        good=q>1.e-14
        x,q=grid[good],q[good]
        q/=sum(q)
        def objective(theta):
            err=(_scaled_prices(x,q,theta,k)-y)*weight
            return float(err@err)
        opt=minimize_scalar(objective,bounds=(.65,1.55),method="bounded",options={"xatol":.0005})
        scaled=_scaled_prices(x,q,opt.x,grid)
        predictions.append(engine.convex_put(grid,scaled))
    if len(predictions)==1:return predictions[0]
    mat=np.array(predictions)
    residual=np.array([np.interp(k,grid,c)-y for c in mat])*weight
    gram=residual@residual.T/len(k)
    unit=max(np.min(np.diag(gram)),(floor*.10)**2,1.e-14)
    norm=gram/unit+.012*np.eye(len(mat))
    w0=np.full(len(mat),1./len(mat))
    opt=minimize(lambda w:w@norm@w,w0,method="SLSQP",jac=lambda w:2*norm@w,
                 bounds=[(0.,1.)]*len(mat),constraints=[{"type":"eq","fun":lambda w:w.sum()-1.,"jac":lambda w:np.ones_like(w)}],
                 options={"ftol":1.e-11,"maxiter":150})
    if not opt.success:
        return mat[int(np.argmin(gram.diagonal()))]
    w=np.maximum(opt.x,0.)
    return (w/w.sum())@mat
