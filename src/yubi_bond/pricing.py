"""Exact (Decimal) pricing: yield <-> price, accrued, duration, convexity, DV01.

Formulation (street / ISMA-Excel convention, generalised):
    P_dirty(y) = sum_k CF_k * (1 + y/m)^(-e_k)
where m is the yield compounding frequency and e_k the exponent (in yield periods)
of cash flow k: e_k = w + sum of period-units between the first future flow and k,
w = (days settle->next accrual end) / (days in the reference period). Regular
periods have unit length exactly 1, so discount factors are built by *repeated
multiplication* (one pow() per evaluation, not one per flow).
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .cashflows import build_cashflows
from .ctx import exact, dec, make_context, ONE, ZERO, TWO
from .daycount import DayCount, days, year_fraction
from .termsheet import TermSheet

from decimal import localcontext

BP = Decimal("0.0001")
_Y_TOL = Decimal("1e-24")


class YieldNotFound(ValueError):
    pass


@dataclass(frozen=True)
class Prepared:
    """Everything that depends on (term sheet, settlement) but not on yield/price.
    Reusable across millions of yield/price evaluations."""
    ts: TermSheet
    settle: date
    accrued: Decimal
    cfs: tuple          # Decimal cash amounts (per face_value)
    exps: tuple         # exponent e_k in yield periods
    steps: tuple        # e_k - e_{k-1} (steps[0] = e_0)
    fy: int             # yield compounding frequency
    pay_dates: tuple


@dataclass(frozen=True)
class PriceResult:
    clean: Decimal
    dirty: Decimal
    accrued: Decimal
    ytm: Decimal
    macaulay: Decimal      # years
    modified: Decimal      # years
    convexity: Decimal
    dv01: Decimal          # price change per 1bp, per face_value


def _E(ts: TermSheet, p) -> Decimal:
    """Reference-period length in day-count units."""
    if ts.day_count in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360):
        return Decimal(360) / Decimal(ts.frequency)
    return Decimal((p.ref_end - p.ref_start).days)


def accrued_interest(ts: TermSheet, settle: date) -> Decimal:
    return prepare(ts, settle).accrued


@lru_cache(maxsize=65536)
def prepare(ts: TermSheet, settle: date) -> Prepared:
    with localcontext(make_context()):
        if settle < ts.issue_date:
            raise ValueError("settlement before issue")
        flows = build_cashflows(ts)
        fut = [i for i, c in enumerate(flows) if c.pay > settle]
        if not fut:
            raise ValueError("no future cash flows: settlement at/after final payment")
        i0 = fut[0]
        p0 = flows[i0].period
        fy = ts.yfreq
        accrued = ZERO
        if ts.frequency == 0:
            e = [year_fraction(ts.day_count, settle, flows[i0].pay) * fy]
        else:
            E0 = _E(ts, p0)
            w0 = ZERO if settle >= p0.end else Decimal(days(ts.day_count, settle, p0.end)) / E0
            if settle >= p0.end:
                accrued = flows[i0].coupon
            elif settle > p0.start:
                yf = year_fraction(ts.day_count, p0.start, settle, p0.ref_start, p0.ref_end, ts.frequency)
                accrued = ts.face_value * flows[i0].rate * flows[i0].outstanding * yf
            conv = Decimal(fy) / Decimal(ts.frequency)  # coupon periods -> yield periods
            e, cur = [], w0
            for j in fut:
                p = flows[j].period
                if j != i0:
                    cur += ONE if p.regular else Decimal(days(ts.day_count, p.start, p.end)) / _E(ts, p)
                e.append(cur)
            e = [x * conv for x in e]
        steps = [e[0]] + [e[k] - e[k - 1] for k in range(1, len(e))]
        return Prepared(ts, settle, accrued, tuple(flows[j].total for j in fut), tuple(e),
                        tuple(steps), fy, tuple(flows[j].pay for j in fut))


def _pv_terms(prep: Prepared, y: Decimal):
    base = ONE + y / prep.fy
    if base <= 0:
        raise YieldNotFound("yield <= -100% of compounding frequency")
    v = ONE / base
    df, pvs = None, []
    for cf, st in zip(prep.cfs, prep.steps):
        mult = v if st == ONE else v ** st
        df = mult if df is None else df * mult
        pvs.append(cf * df)
    return base, pvs


def _dirty_and_slope(prep: Prepared, y: Decimal):
    base, pvs = _pv_terms(prep, y)
    dirty = sum(pvs, ZERO)
    slope = -sum((pv * e for pv, e in zip(pvs, prep.exps)), ZERO) / (prep.fy * base)
    return dirty, slope


@exact
def price_from_yield(prep: Prepared, y) -> PriceResult:
    y = dec(y)
    base, pvs = _pv_terms(prep, y)
    dirty = sum(pvs, ZERO)
    fy = Decimal(prep.fy)
    mac = sum((pv * e / fy for pv, e in zip(pvs, prep.exps)), ZERO) / dirty
    mod = mac / base
    conv = sum((pv * e * (e + ONE) for pv, e in zip(pvs, prep.exps)), ZERO) / (fy * fy * base * base) / dirty
    return PriceResult(dirty - prep.accrued, dirty, prep.accrued, y, mac, mod, conv, mod * dirty * BP)


@exact
def yield_from_price(prep: Prepared, price, kind: str = "clean") -> PriceResult:
    price = dec(price)
    if kind not in ("clean", "dirty"):
        raise ValueError("kind must be 'clean' or 'dirty'")
    target = price + prep.accrued if kind == "clean" else price
    if target <= 0:
        raise YieldNotFound("non-positive price")
    lo = -Decimal(prep.fy) * Decimal("0.5")      # domain: per-period discount base >= 0.5 (yield >= -50% x m)
    hi = Decimal(100)
    if not (_dirty_and_slope(prep, lo)[0] >= target >= _dirty_and_slope(prep, hi)[0]):
        raise YieldNotFound("price outside attainable range for any yield in bracket")
    y = prep.ts.rate_on(prep.settle) if prep.ts.frequency else Decimal("0.05")
    for _ in range(200):
        p, dp = _dirty_and_slope(prep, y)
        err = p - target
        if err == 0:
            break
        if err > 0:
            lo = y      # model price too high -> yield too low
        else:
            hi = y
        ynew = y - err / dp
        if not (lo < ynew < hi):
            ynew = (lo + hi) / TWO     # safeguard: bisection
        if abs(ynew - y) < _Y_TOL:
            y = ynew
            break
        y = ynew
    else:
        raise YieldNotFound("solver did not converge")
    return price_from_yield(prep, y)


@exact
def analytics(prep: Prepared, y) -> PriceResult:
    return price_from_yield(prep, y)
