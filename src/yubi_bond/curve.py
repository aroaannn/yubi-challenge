"""Market data: zero curve (continuous comp., ACT/365F time, log-linear discount-factor
interpolation, flat-zero extrapolation) + curve pricing and Z-spread."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import json

from .ctx import exact, dec, ZERO, ONE, TWO
from .pricing import Prepared, PriceResult, YieldNotFound


@dataclass(frozen=True)
class ZeroCurve:
    ref_date: date
    pillars: tuple  # ((date, Decimal zero_rate), ...) strictly ascending, all > ref_date

    def __post_init__(self):
        ds = [d for d, _ in self.pillars]
        if not ds or ds != sorted(set(ds)) or ds[0] <= self.ref_date:
            raise ValueError("pillars must be non-empty, strictly ascending, after ref_date")

    def _t(self, d: date) -> Decimal:
        return Decimal((d - self.ref_date).days) / Decimal(365)

    def ln_df(self, d: date) -> Decimal:
        t = self._t(d)
        pts = [(self._t(pd), -z * self._t(pd)) for pd, z in self.pillars]  # (t, ln DF)
        if t <= 0:
            return ZERO
        if t <= pts[0][0]:
            return -self.pillars[0][1] * t
        if t >= pts[-1][0]:
            return -self.pillars[-1][1] * t
        for (t0, l0), (t1, l1) in zip(pts, pts[1:]):
            if t0 <= t <= t1:
                return l0 + (l1 - l0) * (t - t0) / (t1 - t0)
        raise AssertionError("unreachable")

    @exact
    def df(self, d: date) -> Decimal:
        return self.ln_df(d).exp()


def load_curve(path: str) -> ZeroCurve:
    with open(path) as fh:
        o = json.load(fh, parse_float=Decimal)
    return ZeroCurve(date.fromisoformat(o["ref_date"]),
                     tuple((date.fromisoformat(d), dec(r)) for d, r in o["pillars"]))


def _pv(prep: Prepared, curve: ZeroCurve, s: Decimal):
    ts0 = curve._t(prep.settle)
    base = curve.ln_df(prep.settle)
    pvs, taus = [], []
    for cf, pd in zip(prep.cfs, prep.pay_dates):
        tau = curve._t(pd) - ts0
        pvs.append(cf * (curve.ln_df(pd) - base - s * tau).exp())
        taus.append(tau)
    return pvs, taus


@exact
def price_from_curve(prep: Prepared, curve: ZeroCurve, spread=0) -> PriceResult:
    """Value at settlement off the curve (+ continuous Z-spread). Returns clean/dirty;
    yield-based analytics are filled by solving the equivalent YTM."""
    from .pricing import yield_from_price
    pvs, _ = _pv(prep, curve, dec(spread))
    dirty = sum(pvs, ZERO)
    return yield_from_price(prep, dirty, kind="dirty")


@exact
def z_spread(prep: Prepared, curve: ZeroCurve, clean_price) -> Decimal:
    target = dec(clean_price) + prep.accrued
    lo, hi = Decimal("-0.5"), Decimal(5)
    f = lambda s: sum(_pv(prep, curve, s)[0], ZERO)
    if not (f(lo) >= target >= f(hi)):
        raise YieldNotFound("price outside attainable Z-spread range")
    s = ZERO
    for _ in range(200):
        pvs, taus = _pv(prep, curve, s)
        err = sum(pvs, ZERO) - target
        if err == 0:
            return s
        lo, hi = (s, hi) if err > 0 else (lo, s)
        d = -sum((p * t for p, t in zip(pvs, taus)), ZERO)
        new = s - err / d
        if not (lo < new < hi):
            new = (lo + hi) / TWO
        if abs(new - s) < Decimal("1e-24"):
            return new
        s = new
    raise YieldNotFound("Z-spread solver did not converge")
