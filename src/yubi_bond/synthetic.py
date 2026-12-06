"""Seeded random term-sheet generator used for stress tests and benchmarks."""
from __future__ import annotations
import random
from datetime import date, timedelta
from decimal import Decimal

from .dates import add_months
from .daycount import DayCount
from .calendar_ import BusinessDayConvention
from .schedule import generate_periods
from .termsheet import TermSheet


def random_termsheet(rng: random.Random, i: int = 0):
    """-> (TermSheet, settle_date)"""
    freq = rng.choice([0, 1, 2, 2, 2, 4, 12])
    dcs = [d for d in DayCount if not (freq == 0 and d == DayCount.ACT_ACT_ICMA)]
    issue = date(rng.randint(2012, 2025), rng.randint(1, 12), rng.randint(1, 28))
    maturity = add_months(issue, rng.randint(14, 360), eom=rng.random() < 0.3)
    if freq and rng.random() < 0.3:   # month-end maturities exercise EOM rules
        maturity = add_months(maturity, 0, False).replace(day=1)
        maturity = add_months(maturity, 1, False) - timedelta(days=1)
    hol = frozenset(issue + timedelta(days=rng.randint(30, 4000)) for _ in range(rng.randint(0, 25)))
    steps = ((issue, Decimal(rng.randint(0, 1400)) / Decimal(10000)),)
    if freq and rng.random() < 0.2:
        steps += ((add_months(issue, 36), steps[0][1] + Decimal("0.005")),)
    ts = TermSheet(f"SYN{i:06d}", issue, maturity, steps, freq, rng.choice(dcs),
                   rng.choice(list(BusinessDayConvention)), hol, rng.random() < 0.5,
                   yield_frequency=rng.choice([None, None, 1, 2, 4]) if freq else rng.choice([None, 1, 2]))
    if freq and rng.random() < 0.15:
        ends = [p.end for p in generate_periods(ts)[:-1]]
        if len(ends) >= 3:
            a, b = rng.sample(ends, 2)
            ts = TermSheet(**{**ts.__dict__, "amortization": tuple(sorted(((a, Decimal("0.2")), (b, Decimal("0.3")))))})
    last = generate_periods(ts)[-1].start
    span = (last - issue).days
    settle = issue + timedelta(days=rng.randint(0, max(span - 1, 0)))
    return ts, settle
