"""Full scrambled Sobol nets within stress strata, keeping the v0.6 ABI and locks."""
from functools import lru_cache

import numpy as np
from scipy.special import ndtri
from scipy.stats import qmc

from .engine import array, draws_for
from .stratified import Stratified as PairedSobol, allocation, stratified_grid

METHODS = ("sobol", "sobol_anti", "stratified", "stratified_anti")


@lru_cache(maxsize=48)
def full_grid(steps, paths, seed):
    """Draw every point in each stratum. No mirrored normals.

    The first min(T-1,4) indicators are fixed. Any remaining indicators keep
    their Sobol uniforms. Magnitudes on forced branches give paths/n_b after
    multiplication across forced dates, exactly as in native/model.hpp.
    """
    if steps < 2 or paths < 16 or paths & (paths - 1):
        raise ValueError("Need at least two steps and a dyadic budget >= 16")
    d = steps - 1
    m = min(d, 4)
    sizes = allocation(m, paths)
    seeds = np.random.SeedSequence(seed).generate_state(len(sizes))
    grid = np.empty((paths, d, 3), dtype=np.float64)
    start = 0
    for pattern, n in enumerate(sizes):
        net = qmc.Sobol(3*d - m, scramble=True, seed=int(seeds[pattern]))
        u = net.random_base2(n.bit_length()-1)
        x = grid[start:start+n]
        x[:, :, :2] = ndtri(np.clip(u[:, :2*d], 1e-15, 1-1e-15)).reshape(n, d, 2)
        x[:, m:, 2] = u[:, 2*d:]
        scale = (paths/n)**(1.0/m)
        for j in range(m):
            x[:, j, 2] = -scale if pattern & (1 << j) else scale
        start += n
    if start != paths:
        raise ArithmeticError("Incomplete allocation")
    result = grid.reshape(paths, 3*d)
    result.setflags(write=False)
    return result


@lru_cache(maxsize=12)
def ordinary_pairs(steps, paths, seed):
    a = draws_for(steps, paths//2, seed)
    b = a.copy()
    b[:, 0::3] *= -1
    b[:, 1::3] *= -1
    return np.vstack((a, b))


_GRIDS = dict(zip(METHODS, (draws_for, ordinary_pairs, full_grid, stratified_grid)))


class Stratified(PairedSobol):
    """v0.7 engine. The archived v0.6 class and all commitments stay unchanged."""

    def __init__(self, backend="auto", *, method="stratified"):
        if method not in METHODS:
            raise ValueError("Unknown sampling method")
        self.method = method
        super().__init__(backend)

    def _price(self, params, steps, strikes, paths, seed):
        if (len(params) not in (16, 21) or steps < 1 or paths < 2 or paths & (paths-1)):
            raise ValueError("Invalid native input or path budget")
        if steps == 1 or paths < 16 or not params[13]:
            return super()._price(params, steps, strikes, paths, seed)
        grid = _GRIDS[self.method](steps, paths, seed)
        params, strikes = array(params), array(strikes)
        if params.ndim != 1 or strikes.ndim != 1:
            raise ValueError("Expected one-dimensional inputs")
        if self.gpu:
            key = ("v07", self.method, steps, paths, seed)
            return self.gpu.price(params, steps, grid, strikes, key)
        out = np.empty_like(strikes)
        kernel = self.cpu.bg_component_price if len(params) == 21 else self.cpu.bg_price
        if kernel(params, steps, len(grid), grid, strikes, len(strikes), out):
            raise MemoryError("Native pricing buffer unavailable")
        return out
