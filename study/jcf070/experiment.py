"""Native prices for fixed work, the paired decomposition, and fixed deadlines."""
import time
import numpy as np
from better_garch.sobol7 import _GRIDS
from better_garch.stratified import allocation
from better_garch.validation5 import gauss2

from plan import (P, TS, B, K, NAMES, KEYS, METHODS, PAIR, FULL, slot, parameters,
                  write_csv, require)

FWD = P["forward"]


def new_grid(method, t, n, seed):
    # Prevent both the host grid cache and repeated GPU keys from turning a
    # cold grid into a free lookup. Nested draws_for() is cached separately.
    _GRIDS[method].cache_clear()
    if method == "sobol_anti":
        _GRIDS["sobol"].cache_clear()
    return _GRIDS[method](t, n, seed)


def prices(engine, states, t, grid, k=K):
    """The v07 component ABI. Only the current grid stays resident on CUDA."""
    gpu = engine.gpu
    y = np.empty((len(states), len(k)), dtype=np.float64)
    # GPU.price caches grid buffers by key. Drop the association for fresh
    # draws but reuse the capacity of the single allocation across calls.
    key = ("jcf070_slot",)
    if gpu:
        gpu.grids.pop(key, None)
    for i, a in enumerate(states):
        if gpu:
            y[i] = gpu.price(a, t, grid, k, key)  # synchronous download
        elif engine.cpu.bg_component_price(a, t, len(grid), grid, k, len(k), y[i]):
            raise MemoryError("bg_component_price")
    y *= FWD
    if not np.isfinite(y).all():
        raise FloatingPointError("Prix non fini")
    return y


def split_grids(t, n, full, paired):
    """X = common half, Y = next Sobol half, R = sign-reversed half."""
    ids = [[], []]
    start = 0
    m = min(t-1, 4)
    for size in allocation(m, n):
        require(size >= 2 and size % 2 == 0, "La décomposition exige des strates paires")
        mid = start + size//2
        ids[0].append(slice(start, mid))
        ids[1].append(slice(mid, start+size))
        start += size
    def part(grid, j):
        return np.concatenate([grid[z] for z in ids[j]])
    x, y, r = part(full, 0), part(full, 1), part(paired, 1)
    require(np.array_equal(x, part(paired, 0)), "Premiers demi-réseaux différents")
    require(np.array_equal(x[:, 2::3], r[:, 2::3]) and
            np.array_equal(x[:, 0::3], -r[:, 0::3]) and
            np.array_equal(x[:, 1::3], -r[:, 1::3]), "Réflexion incorrecte")
    return x, y, r


def add(rows, values, **tags):
    for name, row in zip(NAMES, values, strict=True):
        rows.append(dict(**tags, case=name, **dict(zip(KEYS, row, strict=True))))


def fixed(engine, out):
    states = parameters()
    records, parts, ref = [], [], []
    largest = 0.
    for t in TS:
        print(f"[référence] T={t}", flush=True)
        for method, seeds in P["ref_seeds"].items():
            for seed in seeds:
                y = prices(engine, states, t, new_grid(method, t, P["ref_paths"], seed))
                add(ref, y, steps=t, method=method, paths=P["ref_paths"], seed=seed)
        if t == 2:
            for order in (96, 128):
                v = np.array([gauss2(a, K, order) for a in states])*FWD
                require(np.isfinite(v).all(), "Quadrature non finie")
                add(ref, v, steps=t, method="gh"+str(order), paths=0, seed=0)
        for n in P["paths"]:
            print(f"[budget fixe] T={t} N={n}", flush=True)
            for seed in P["test_seeds"]:
                grids, ys = {}, {}
                for m in METHODS:
                    grids[m] = new_grid(m, t, n, seed)
                    ys[m] = prices(engine, states, t, grids[m])
                    add(records, ys[m], steps=t, paths=n, seed=seed, method=m)
                if n == 16384:
                    split = split_grids(t, n, grids[FULL], grids[PAIR])
                    x, y, r = [prices(engine, states, t, v) for v in split]
                    for name, vals in zip(("X","Y","R"), (x,y,r), strict=True):
                        add(parts, vals, steps=t, paths=n, seed=seed, part=name)
                    for m, h in ((FULL,y), (PAIR,r)):
                        largest = max(largest, float(np.max(np.abs(ys[m]-(x+h)/2))))
                    require(largest < 1e-6, "Identité des demi-réseaux invalide")
    write_csv(out/"ref_draws.csv", ref)
    write_csv(out/"prices.csv", records)
    write_csv(out/"halves.csv", parts)
    return largest


def trial(draw, base, target_ns, stride, clock=time.perf_counter_ns):
    """Only accept a mean fully available by the common wall-clock deadline."""
    accepted = 0
    mean = None
    last = 0
    start = clock()
    while True:
        require(accepted < stride, "Plage de graines épuisée. Réduire le budget.")
        y = draw(base+accepted)
        new_mean = y if accepted == 0 else mean + (y-mean)/(accepted+1)
        spent = clock() - start
        if spent > target_ns:
            break
        mean, last = new_mean, spent
        accepted += 1
    if not accepted:
        raise RuntimeError("Aucun lot complet. Relancer dans un nouveau dossier avec --ms 1000.")
    return mean, accepted, last/1e6, spent/1e6


def timed(engine, out, ms):
    states = parameters()
    rows, log = [], []
    for i, t in enumerate(TS):
        print(f"[temps égal] T={t} {B['rounds']} tours x {len(METHODS)} méthodes x {ms} ms", flush=True)
        for m in METHODS:
            prices(engine, states, t, new_grid(m, t, B["paths"], B["warm_seeds"][i]))
        for r in range(B["rounds"]):
            start = (i+r) % len(METHODS)
            for j, m in enumerate(METHODS[start:]+METHODS[:start]):
                first = slot(t,r)
                def draw(seed):
                    return prices(engine, states, t, new_grid(m, t, B["paths"], seed))
                y, count, last, end = trial(draw, first, int(ms*1e6), B["stride"])
                tags = dict(steps=t, round=r, method=m)
                log.append(dict(**tags, position=j, target_ms=ms, paths=B["paths"],
                                first_seed=first, batches=count, used_ms=last, stopped_ms=end))
                add(rows, y, **tags)
        write_csv(out/"time_log.csv", log)
        write_csv(out/"time_prices.csv", rows)
