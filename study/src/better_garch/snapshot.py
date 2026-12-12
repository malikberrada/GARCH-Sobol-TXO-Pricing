"""Same-expiry closing quotes and a one-speed risk-neutral prior.

The curve grid depends only on visible quotes. Target strikes enter only the
final piecewise-linear evaluation. Prices are in forward units until evaluation.
"""
from dataclasses import asdict, dataclass
from itertools import product

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.linalg import solveh_banded
from scipy.optimize import minimize_scalar

from .engine import array
from .study import SEED

CAL_PATHS = 128
CURVE_PATHS = 512
INNER = np.round(np.arange(.855, 1.071, .00065), 10)
COARSE = np.round(np.arange(.855, 1.072, .003), 10)


@dataclass(frozen=True)
class Recipe:
    space: str
    smooth: float
    cubic: float
    method: str = "natural"

    def record(self):
        return asdict(self)


def recipes():
    items = [Recipe(s, penalty, cubic) for s, penalty, cubic in
             product(("price", "iv", "logiv", "logprice"), (0., .20, 1., 5.), (0., .65, 1.))]
    items += [Recipe(s, penalty, 1., "pchip") for s, penalty in
              product(("iv", "price", "logiv"), (0., .20, 1.))]
    return items


def fit_candidates(engine, params, chain, *, seed=SEED, paths=CAL_PATHS):
    """Fit one closing level on a common set of visible OTM midpoints."""
    obs = chain.visible
    if not len(obs):
        return {key:params.copy() for key in ("level","shape","flexible")}
    ids = np.unique(np.linspace(0, len(obs)-1, min(19, len(obs))).round().astype(int))
    k = array(obs.strike[ids]/chain.forward)
    midpoint = obs.mid[ids]/(chain.forward*chain.discount)
    gaussian_hn = params[9] == 0. and params[11] == 0. and params[13] == 0.

    def shifted(shape_params, x):
        a = shape_params.copy()
        if gaussian_hn:
            a[5] *= np.exp(x)
        else:
            a[7] += x
        return a

    axes = [(1.,1.)]
    if len(obs) >= 5 and (params[13] or chain.steps > 1):
        axes += [(.45,1.), (1.6,1.), (1.,.4), (1.,2.6), (.5,2.6),
                 (1.5,.4), (.5,.4), (1.5,2.6)]
    best, fitted = np.inf, None
    family = {}
    for i, (shift, weight) in enumerate(axes):
        trial = params.copy()
        if params[13]:
            trial[14] *= shift
            trial[13] = np.clip(trial[13]*weight, .004, .35)
        else:
            trial[3] *= shift
            trial[2] *= weight
        def objective(x):
            raw = engine._price(shifted(trial,x),chain.steps,k,paths,seed)
            residual = raw-midpoint
            return float(residual@residual)

        opt = minimize_scalar(objective, bounds=(-3.5, 3.5), method="bounded",
                              options={"xatol": .0015, "maxiter": 30})
        if opt.success and opt.fun < best:
            best, fitted = opt.fun, shifted(trial,opt.x)
        if fitted is None:
            raise FloatingPointError("Unable to fit the current variance level")
        if i == 0:
            family["level"] = fitted
        if i == min(2,len(axes)-1):
            family["shape"] = fitted
    family["flexible"] = fitted
    return family


def _smooth(x, y, weights, strength):
    """Banded second-difference penalty with unequal strike spacing."""
    n = len(y)
    if not strength or n < 3:
        return y
    h = np.diff(x)
    unit = np.median(h)
    left = unit/h[:-1]
    right = unit/h[1:]
    center = -left-right
    # Upper-band storage of diag(weights) + strength D-transpose D.
    ab = np.zeros((3, n))
    ab[2] = weights
    ab[2,:-2] += strength*left**2
    ab[2,1:-1] += strength*center**2
    ab[2,2:] += strength*right**2
    ab[1,1:-1] += strength*left*center
    ab[1,2:] += strength*center*right
    ab[0,2:] = strength*left*right
    return solveh_banded(ab, weights*y, check_finite=False)


class Smile:
    def __init__(self, engine, chain, params, *, paths=CURVE_PATHS, seed=SEED, flat=False):
        self.engine = engine
        self.fd = chain.forward*chain.discount
        self.forward = chain.forward
        obs = chain.anchors
        x = array(obs.strike/chain.forward)
        sd = engine.implied_sd(x, obs.mid/self.fd)
        ok = np.isfinite(sd) & (sd > 1e-7)
        self.x, self.mid, self.sd = x[ok], obs.mid[ok]/self.fd, sd[ok]
        spread = (obs.ask[ok]-obs.bid[ok])/self.fd
        scale = max(np.median(spread) if len(spread) else 0., 1e-7)
        self.weights = np.clip(scale/np.maximum(spread, 1e-7), .1, 8.)
        self.grid = np.unique(np.r_[INNER, self.x])
        self.full_grid = np.r_[0., self.grid, 3.]
        # Model evaluation on a sparse fixed grid. Quotes enter through separate knots.
        if flat:
            center = np.argsort(np.abs(self.x-1.))[:5]
            level = np.median(self.sd[center]) if len(center) else .018
            self.base_sd = np.full(len(self.grid), level)
        else:
            p = engine._price(params, chain.steps, COARSE, paths, seed)
            st = engine.implied_sd(COARSE, p)
            valid = np.isfinite(st) & (st > 1e-6) & (p > np.maximum(COARSE-1,0)+1.e-9)
            if not valid.any():
                raise FloatingPointError("No numerically resolved prior at the money")
            self.base_sd = np.interp(self.grid, COARSE[valid], st[valid])
        self.base = engine.black_put(self.grid, self.base_sd)
        self.ix = np.searchsorted(self.grid,self.x)
        self._cache = {}

    def curve(self, rule):
        engine, g, x = self.engine, self.grid, self.x
        if len(x) < 2:
            raw = self.base
        else:
            key = (rule.space, rule.smooth)
            item = self._cache.get(key)
            if item is None:
                if rule.space == "price":
                    y = self.mid - self.base[self.ix]
                elif rule.space == "logprice":
                    y = np.log((self.mid+1.e-7)/(self.base[self.ix]+1.e-7))
                elif rule.space == "iv":
                    y = self.sd-self.base_sd[self.ix]
                elif rule.space == "logiv":
                    y = np.log(self.sd/self.base_sd[self.ix])
                else:
                    raise ValueError("Unknown correction space")
                y = _smooth(x,y,self.weights,rule.smooth)
                xi = np.clip(g,x[0],x[-1])
                linear = np.interp(xi,x,y)
                item = (y, xi, linear, {})
                self._cache[key] = item
            y, xi, linear, nonlinear = item
            adj = linear
            if rule.cubic and len(x) >= 3:
                if rule.method not in nonlinear:
                    interp = (PchipInterpolator(x,y) if rule.method == "pchip" else
                              CubicSpline(x,y,bc_type="natural"))
                    nonlinear[rule.method] = interp(xi)
                adj = linear + rule.cubic*(nonlinear[rule.method]-linear)
            # Outside the observed envelope the correction decays toward the fitted GARCH prior.
            if g[0] < x[0] or g[-1] > x[-1]:
                adj = adj*np.exp(-np.abs(g-xi)/.015)
            if rule.space == "price":
                raw = self.base + adj
            elif rule.space == "logprice":
                raw = (self.base+1.e-7)*np.exp(np.clip(adj,-12.,12.))-1.e-7
            else:
                sd = (self.base_sd + adj if rule.space == "iv" else
                      self.base_sd*np.exp(np.clip(adj,-5.,5.)))
                raw = engine.black_put(g,np.clip(sd,1.e-5,2.))
        return engine.convex_put(self.full_grid, np.r_[0.,raw,2.])

    def combined_curve(self, components):
        # A convex combination preserves the boundary conditions and butterfly inequalities.
        return sum(item["weight"]*self.curve(Recipe(**item["recipe"])) for item in components)

    def price_curve(self, curve, strikes):
        k = array(np.atleast_1d(strikes))/self.forward
        if not np.isfinite(k).all() or np.any(k <= 0):
            raise ValueError("Strikes must be finite and positive")
        return self.fd*np.where(k>3.,k-1.,np.interp(k,self.full_grid,curve))

    def price(self, rule, strikes):
        return self.price_curve(self.curve(rule),strikes)
