"""Benchmarks: exact-path latency percentiles, multi-process throughput, NumPy bulk path, parity."""
from __future__ import annotations
import os, platform, random, statistics, sys, time
from decimal import Decimal

import numpy as np

from .batch import Request, price_many
from .fast import FastBook
from .pricing import prepare, price_from_yield, yield_from_price
from .synthetic import random_termsheet


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def run(n_bonds: int = 1000, n_bulk: int = 1_000_000, seed: int = 7) -> dict:
    rng = random.Random(seed)
    items = [random_termsheet(rng, i) for i in range(n_bonds)]
    t0 = time.perf_counter()
    preps = [prepare(ts, st) for ts, st in items]
    t_prep = time.perf_counter() - t0
    ys = [Decimal(rng.randint(100, 1400)) / Decimal(10000) for _ in preps]

    lat_p, res = [], []
    for p, y in zip(preps, ys):
        t = time.perf_counter(); res.append(price_from_yield(p, y)); lat_p.append((time.perf_counter() - t) * 1e6)
    lat_y = []
    for p, r in zip(preps, res):
        t = time.perf_counter(); yield_from_price(p, r.clean); lat_y.append((time.perf_counter() - t) * 1e6)

    reqs = [Request(ts, st, yield_=y) for (ts, st), y in zip(items, ys)]
    workers = os.cpu_count() or 1
    t = time.perf_counter(); price_many(reqs * 4, workers=1); single = 4 * n_bonds / (time.perf_counter() - t)
    t = time.perf_counter(); price_many(reqs * 4, workers=workers); multi = 4 * n_bonds / (time.perf_counter() - t)

    book = FastBook(preps)
    yf = np.array([float(y) for y in ys])
    fast_dirty = book.dirty(yf)
    exact_dirty = np.array([float(r.dirty) for r in res])
    rel = float(np.max(np.abs(fast_dirty - exact_dirty) / exact_dirty))
    clean_f = np.array([float(r.clean) for r in res])
    ysolve = book.solve_yield(clean_f)
    ydiff = float(np.nanmax(np.abs(ysolve - yf)))

    idx = np.random.default_rng(seed).integers(0, n_bonds, n_bulk)
    ybulk = np.random.default_rng(seed + 1).uniform(0.01, 0.14, n_bulk)
    t = time.perf_counter(); book.dirty(ybulk, idx); t_bulk = time.perf_counter() - t
    cb = book.clean(ybulk[:100_000], idx[:100_000])
    t = time.perf_counter(); book.solve_yield(cb, idx[:100_000]); t_solve = time.perf_counter() - t

    return {
        "env": {"python": sys.version.split()[0], "numpy": np.__version__, "platform": platform.platform(),
                "cpus": workers, "seed": seed, "bonds": n_bonds, "bulk_pairs": n_bulk},
        "prepare_ms_per_bond": round(t_prep / n_bonds * 1e3, 3),
        "exact_price_us": {"p50": round(_pct(lat_p, .5)), "p95": round(_pct(lat_p, .95)), "p99": round(_pct(lat_p, .99))},
        "exact_yield_solve_us": {"p50": round(_pct(lat_y, .5)), "p95": round(_pct(lat_y, .95)), "p99": round(_pct(lat_y, .99))},
        "exact_throughput_prices_per_s": {"1_worker": round(single), f"{workers}_workers": round(multi)},
        "bulk_float_prices_per_s": round(n_bulk / t_bulk),
        "bulk_float_yield_solves_per_s": round(100_000 / t_solve),
        "float_vs_decimal": {"max_rel_err_dirty": rel, "max_abs_err_yield": ydiff},
    }
