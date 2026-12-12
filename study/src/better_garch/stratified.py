"""Fixed-stratum randomized Sobol rule for a two-normal innovation.

Each pattern of early Bernoulli indicators is integrated separately. Its
probability depends on the current option parameters, but all digital nets
are reusable throughout a calibration. The last move is analytic.
"""
from functools import lru_cache

import numpy as np
from scipy.special import ndtri
from scipy.stats import qmc

from .engine import Engine, array, draws_for


def allocation(m, n):
    if not 1 <= m <= 4 or n < 2**m or n & (n-1):
        raise ValueError("Need a dyadic budget covering every early event pattern")
    # Allocate by largest mass per point at a fixed design probability.
    # Powers of two keep each net balanced. The empirical masses never
    # replace the true probabilities in the option integrator.
    q = .10
    probs = [q**i.bit_count()*(1.-q)**(m-i.bit_count()) for i in range(1 << m)]
    sizes = [1]*len(probs)
    remaining = n - len(sizes)
    while remaining:
        j = max((k for k, v in enumerate(sizes) if v <= remaining),
                key=lambda k: probs[k]/sizes[k])
        remaining -= sizes[j]
        sizes[j] *= 2
    return sizes


@lru_cache(maxsize=48)
def stratified_grid(steps, paths, seed):
    if steps <= 1 or paths < 16:
        return draws_for(steps, paths, seed)
    d = steps - 1
    m = min(d, 4)
    out = np.empty((paths, 3*d), dtype=float)
    start = 0
    sizes = allocation(m, paths)
    seeds = np.random.SeedSequence(seed).generate_state(len(sizes))
    for pattern, n in enumerate(sizes):
        net = qmc.Sobol(3*d-m, scramble=True, seed=int(seeds[pattern]))
        # Pair z and -z conditionally on identical event indicators.
        count = max(1, n//2)
        u = net.random_base2(count.bit_length()-1)
        gauss = ndtri(np.clip(u[:, :2*d], 1.e-15, 1.-1.e-15))
        x = out[start:start+n].reshape(n, d, 3)
        x[:count, :, :2] = gauss.reshape(count, d, 2)
        x[:count, m:, 2] = u[:, 2*d:]
        if n > 1:
            x[count:, :, :2] = -x[:count, :, :2]
            x[count:, m:, 2] = u[:, 2*d:]
        for j in range(m):
            # Each component contributes a factor > 1. Their product
            # equals paths/n. The sign forces the Bernoulli outcome.
            x[:, j, 2] = (-1. if pattern & (1 << j) else 1.)*(paths/n)**(1./m)
        start += n
    return out


class Stratified(Engine):
    def _price(self, params, steps, strikes, paths, seed):
        if steps == 1 or paths < 16 or not params[13]:
            return super()._price(params, steps, strikes, paths, seed)
        if len(params) not in (16, 21) or paths & (paths-1):
            raise ValueError("Invalid native specification or path count")
        grid = stratified_grid(steps, paths, seed)
        if self.gpu:
            return self.gpu.price(params, steps, grid, strikes, ("strata",steps,paths,seed))
        result = np.empty_like(strikes)
        pricer = self.cpu.bg_component_price if len(params)==21 else self.cpu.bg_price
        if pricer(params, steps, paths, grid, strikes, len(strikes), result):
            raise MemoryError("Cannot reserve stratification workspace")
        return result
