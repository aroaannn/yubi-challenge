"""Term sheet -> exact cash-flow ladder (per `face_value`)."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .daycount import year_fraction
from .schedule import Period, generate_periods
from .termsheet import TermSheet


@dataclass(frozen=True)
class CashFlow:
    period: Period
    rate: Decimal
    outstanding: Decimal   # fraction of original face outstanding during the period
    coupon: Decimal
    principal: Decimal

    @property
    def total(self) -> Decimal:
        return self.coupon + self.principal

    @property
    def pay(self) -> date:
        return self.period.pay


@lru_cache(maxsize=4096)
def build_cashflows(ts: TermSheet) -> tuple[CashFlow, ...]:
    from .ctx import make_context
    from decimal import localcontext
    with localcontext(make_context()):
        periods = generate_periods(ts)
        ends = {p.end for p in periods}
        for d, _ in ts.amortization:
            if d not in ends or d == ts.maturity_date:
                raise ValueError(f"amortization date {d} must be an interior coupon period end")
        amort = dict(ts.amortization)
        out, outstanding = [], Decimal(1)
        for i, p in enumerate(periods):
            rate = ts.rate_on(p.start) if ts.frequency else Decimal(0)
            yf = year_fraction(ts.day_count, p.start, p.end, p.ref_start, p.ref_end, ts.frequency or None)
            coupon = ts.face_value * rate * outstanding * yf
            last = i == len(periods) - 1
            repay = outstanding if last else amort.get(p.end, Decimal(0))
            out.append(CashFlow(p, rate, outstanding, coupon, ts.face_value * repay))
            outstanding -= repay
        assert outstanding == 0, "principal must fully amortize"
        return tuple(out)
