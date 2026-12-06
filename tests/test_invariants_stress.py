"""System invariants under randomized (seeded) stress; cross-process determinism; float/Decimal parity."""
import json, os, random, subprocess, sys, tempfile
from datetime import date
from decimal import Decimal as D
import numpy as np
from decimal import localcontext
from yubi_bond.ctx import make_context
import pytest
from yubi_bond.synthetic import random_termsheet
from yubi_bond.pricing import prepare, price_from_yield, yield_from_price
from yubi_bond.cashflows import build_cashflows
from yubi_bond.fast import FastBook
from yubi_bond.batch import Request, price_many

RNG = random.Random(20260207)
ITEMS = [random_termsheet(RNG, i) for i in range(400)]
YIELDS = [D(RNG.randint(-50, 1800)) / D(10000) for _ in ITEMS]


def test_cashflow_invariants():
    for ts, _ in ITEMS:
        cfs = build_cashflows(ts)
        assert sum(c.principal for c in cfs) == ts.face_value            # principal fully repaid, exactly once
        assert all(c.coupon >= 0 and c.principal >= 0 for c in cfs)
        pays = [c.pay for c in cfs]
        assert pays == sorted(pays)                                       # monotone payment dates
        assert cfs[-1].period.end == ts.maturity_date
        if ts.business_day.value != "UNADJUSTED":
            assert all(ts.calendar.is_business_day(p) for p in pays)


def test_price_yield_roundtrip_and_identity():
    for (ts, st), y in zip(ITEMS, YIELDS):
        prep = prepare(ts, st)
        r = price_from_yield(prep, y)
        with localcontext(make_context()):
            assert abs(r.dirty - r.clean - r.accrued) < D("1e-30")
        assert r.accrued >= 0 and r.dirty > 0
        assert r.modified > 0 and r.convexity > 0
        assert abs(yield_from_price(prep, r.clean).ytm - y) < D("1e-24"), ts


def test_monotonic_price_in_yield():
    for ts, st in ITEMS[:150]:
        prep = prepare(ts, st)
        ps = [price_from_yield(prep, D(i) / 100).dirty for i in (-1, 1, 3, 6, 10, 20)]
        assert all(a > b for a, b in zip(ps, ps[1:]))


def test_float_bulk_path_parity_with_decimal():
    preps = [prepare(ts, st) for ts, st in ITEMS]
    book = FastBook(preps)
    exact = [price_from_yield(p, y) for p, y in zip(preps, YIELDS)]
    f = book.dirty(np.array([float(y) for y in YIELDS]))
    e = np.array([float(r.dirty) for r in exact])
    assert np.max(np.abs(f - e) / e) < 1e-11
    ys = book.solve_yield(np.array([float(r.clean) for r in exact]))
    assert np.nanmax(np.abs(ys - np.array([float(y) for y in YIELDS]))) < 1e-9


def test_batch_parallel_equals_serial_and_preserves_order():
    reqs = [Request(ts, st, yield_=y) for (ts, st), y in zip(ITEMS[:96], YIELDS)]
    assert price_many(reqs, workers=1) == price_many(reqs, workers=2, chunk=8)


def test_bit_exact_across_processes_and_hash_seeds():
    outs = []
    for seed in ("0", "12345"):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": os.path.join(os.path.dirname(__file__), "..", "src")}
            subprocess.run([sys.executable, "-m", "yubi_bond.cli", "run", "--no-bench", "--out", d],
                           check=True, env=env, capture_output=True)
            outs.append(json.load(open(os.path.join(d, "results.json")))["sha256"])
    assert outs[0] == outs[1]
