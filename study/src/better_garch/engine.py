"""Risk-neutral European put and call pricing in index points."""
import ctypes as ct
import platform
import sys
from dataclasses import dataclass, astuple
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import ndtri
from scipy.stats import qmc

BIN = Path(__file__).with_name("bin")


@dataclass(frozen=True)
class HestonNandi:
    omega: float
    beta: float
    alpha: float
    gamma: float
    equity_premium: float


@dataclass(frozen=True)
class Risk:
    level: float = 0.
    fast_persistence: float = 0.
    slow_persistence: float = 0.
    fast_noise: float = 0.
    slow_noise: float = 0.
    stress_probability: float = 0.
    stress_shift: float = 0.
    stress_scale: float = 1.


def array(x):
    return np.ascontiguousarray(x, dtype=np.float64)


@lru_cache(maxsize=32)
def draws_for(steps, paths, seed):
    if steps == 1:
        return np.zeros((1, 1), dtype=np.float64)
    sample = qmc.Sobol(3*(steps-1), scramble=True, seed=seed).random_base2(paths.bit_length()-1)
    for off in (0, 1):
        u = sample[:, off::3]
        u[:] = ndtri(np.clip(u, 1e-15, 1-1e-15))
    return array(sample)


class Engine:
    def __init__(self, backend="auto"):
        if backend not in ("cpu", "cuda", "auto"):
            raise ValueError("backend must be cpu, cuda or auto")
        binary = "better_garch.dll" if sys.platform == "win32" else ("libbetter_garch.dylib" if sys.platform=="darwin" else "libbetter_garch.so")
        self.cpu = ct.CDLL(str(BIN/binary))
        ptr = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
        self.cpu.bg_price.argtypes = [ptr, ct.c_int, ct.c_int, ptr, ptr, ct.c_int, ptr]
        self.cpu.bg_price.restype = ct.c_int
        self.cpu.bg_component_price.argtypes = self.cpu.bg_price.argtypes
        self.cpu.bg_component_price.restype = ct.c_int
        self.cpu.bg_component_filter.argtypes = [ptr,ptr,ct.c_int,ptr]
        self.cpu.bg_component_filter.restype = None
        self.cpu.bg_iv.argtypes = [ptr, ptr, ct.c_int, ptr]
        self.cpu.bg_iv.restype = None
        self.cpu.bg_filter.argtypes = [ptr,ct.c_double,ptr,ct.c_int,ptr]
        self.cpu.bg_filter.restype = None
        self.cpu.bg_black_grid.argtypes = [ptr, ptr, ct.c_int, ptr]
        self.cpu.bg_black_grid.restype = None
        self.cpu.bg_convex_grid.argtypes = [ptr, ptr, ct.c_int, ptr]
        self.cpu.bg_convex_grid.restype = ct.c_int
        self.gpu = None
        self.reason = None
        if backend != "cpu":
            from .cuda import GPU
            try:
                self.gpu = GPU(BIN/"engine.ptx")
            except (OSError, RuntimeError, AttributeError) as exc:
                if backend == "cuda":
                    raise RuntimeError(f"CUDA requested: {exc}") from exc
                self.reason = str(exc)
        self.name = self.gpu.name if self.gpu else "C++ CPU " + platform.machine()

    def close(self):
        if self.gpu:
            self.gpu.close()
            self.gpu = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def variance_path(self, physical, initial, excess):
        excess = array(excess)
        if excess.ndim != 1 or not np.isfinite(excess).all() or initial <= 0:
            raise ValueError("Expected finite excess log returns and positive initial variance")
        out = np.empty_like(excess)
        self.cpu.bg_filter(array(astuple(physical)),initial,excess,len(excess),out)
        return out

    def implied_sd(self, strike_ratio, normalized_put):
        k, p = array(strike_ratio), array(normalized_put)
        if k.ndim != 1 or p.shape != k.shape or np.any(k <= 0):
            raise ValueError("Expected aligned vectors of positive strikes and normalized put prices")
        result = np.empty_like(k)
        self.cpu.bg_iv(k,p,len(k),result)
        return result

    def black_put(self, k, sd):
        k, sd = array(k), array(sd)
        if k.ndim != 1 or k.shape != sd.shape or np.any(k <= 0) or np.any(sd <= 0):
            raise ValueError("Invalid Black strikes or total standard deviations")
        result = np.empty_like(k)
        self.cpu.bg_black_grid(k, sd, len(k), result)
        return result

    def convex_put(self, k, raw):
        k, raw = array(k), array(raw)
        if k.ndim != 1 or k.shape != raw.shape:
            raise ValueError("Unaligned convex grid")
        result = np.empty_like(k)
        if self.cpu.bg_convex_grid(k, raw, len(k), result):
            raise ValueError("Invalid convex grid")
        return result

    def _price(self, params, steps, strikes, paths, seed):
        grid = draws_for(steps,paths,seed)
        if self.gpu:
            return self.gpu.price(params,steps,grid,strikes,(steps,paths,seed))
        result = np.empty_like(strikes)
        if len(params) not in (16,21):
            raise ValueError("Expected sixteen or twenty-one native parameters")
        pricer = self.cpu.bg_component_price if len(params)==21 else self.cpu.bg_price
        if pricer(params,steps,len(grid),grid,strikes,len(strikes),result):
            raise MemoryError("Native conditional path buffer could not be allocated")
        return result

    def martingale_put(self, params, steps, strikes, paths, seed):
        """Normalize the numerical terminal forward for a coherent risk-neutral prior slice."""
        mean = self._price(params,steps,array([-1.]),paths,seed)[0]
        if not np.isfinite(mean) or mean<=0:
            raise FloatingPointError("Invalid terminal first moment")
        return self._price(params,steps,array(strikes*mean),paths,seed)/mean

    def price(self, physical, risk, *, next_variance, forward, strikes, steps, discount=1.,
              fast=0., slow=0., paths=2048, seed=1069, side="put"):
        strikes = array(np.atleast_1d(strikes))
        if (not isinstance(steps, (int,np.integer)) or not 1 <= steps <= 252 or
            not isinstance(paths,int) or paths < 2 or paths & (paths-1) or
            side not in ("put","call") or strikes.ndim!=1 or not len(strikes) or
            np.any(~np.isfinite(strikes)) or np.any(strikes<=0)):
            raise ValueError("Invalid strikes, side, steps (1..252), or paths (power of two >= 2)")
        if (not np.isfinite([next_variance,forward,discount,fast,slow,*astuple(physical),*astuple(risk)]).all()
            or min(next_variance,forward,discount)<=0 or physical.alpha<0 or physical.omega<=0 or physical.beta<0
            or not 0<=risk.stress_probability<1 or risk.stress_scale<=0
            or max(abs(risk.fast_persistence),abs(risk.slow_persistence))>=1
            or min(risk.fast_noise,risk.slow_noise)<0):
            raise ValueError("Invalid dynamics, scale or state")
        params = pack(physical,risk,next_variance,fast,slow)
        result = forward*discount*self._price(params,int(steps),array(strikes/forward),paths,seed)
        if not np.isfinite(result).all():
            raise FloatingPointError("Pricing overflow for the supplied parameters")
        # Finite quadrature can undershoot intrinsic on deep ITM puts by its integration error.
        intrinsic_spread = discount*(strikes-forward)
        result = np.maximum(result, np.maximum(intrinsic_spread,0.))
        return result if side=="put" else np.maximum(result-intrinsic_spread,0.)


def pack(p,r,h,fast,slow):
    return array([p.omega,p.beta,p.alpha,p.gamma,p.equity_premium,h,r.level,fast,slow,
                  r.fast_persistence,r.slow_persistence,r.fast_noise,r.slow_noise,
                  r.stress_probability,r.stress_shift,r.stress_scale])
