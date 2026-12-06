"""Immutable, validated term sheet + JSON loader (floats are parsed as Decimal)."""
from __future__ import annotations
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional, Tuple

from .calendar_ import BusinessDayConvention, Calendar
from .daycount import DayCount
from .ctx import dec

__all__ = ["TermSheet", "DayCount", "BusinessDayConvention", "load_termsheets"]


@dataclass(frozen=True)
class TermSheet:
    isin: str
    issue_date: date
    maturity_date: date
    coupon_steps: Tuple[Tuple[date, Decimal], ...]   # (effective_from, annual rate); 1 entry = fixed
    frequency: int                                    # coupons / year; 0 = zero coupon
    day_count: DayCount = DayCount.THIRTY_360_US
    business_day: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    holidays: frozenset = frozenset()
    eom: bool = True
    first_coupon_date: Optional[date] = None
    amortization: Tuple[Tuple[date, Decimal], ...] = ()  # (period-end date, fraction of ORIGINAL face repaid)
    face_value: Decimal = Decimal(100)
    yield_frequency: Optional[int] = None             # compounding of quoted yield; default = coupon freq (1 if zero)

    def __post_init__(self):
        if self.frequency not in (0, 1, 2, 3, 4, 6, 12):
            raise ValueError(f"unsupported frequency {self.frequency}")
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity must be after issue")
        if not self.coupon_steps and self.frequency != 0:
            raise ValueError("coupon_steps required for coupon-bearing bond")
        if self.frequency == 0 and self.day_count == DayCount.ACT_ACT_ICMA:
            raise ValueError("ACT/ACT ICMA needs coupon periods; unusable for zero-coupon")
        if self.frequency == 0 and self.amortization:
            raise ValueError("zero-coupon bullet cannot amortize")
        if any(r < 0 for _, r in self.coupon_steps):
            raise ValueError("negative coupon")
        if list(self.coupon_steps) != sorted(self.coupon_steps, key=lambda x: x[0]):
            raise ValueError("coupon_steps must be date-sorted")
        if self.coupon_steps and self.coupon_steps[0][0] > self.issue_date:
            raise ValueError("first coupon step must be effective at/before issue")
        tot = sum((f for _, f in self.amortization), Decimal(0))
        if any(f <= 0 for _, f in self.amortization) or tot >= 1:
            raise ValueError("amortization fractions must be >0 and sum to < 1 (rest repaid at maturity)")
        if self.face_value <= 0:
            raise ValueError("face value must be positive")

    @property
    def calendar(self) -> Calendar:
        return Calendar(holidays=self.holidays)

    @property
    def yfreq(self) -> int:
        return self.yield_frequency or (self.frequency or 1)

    def rate_on(self, d: date) -> Decimal:
        r = self.coupon_steps[0][1] if self.coupon_steps else Decimal(0)
        for eff, rate in self.coupon_steps:
            if eff <= d:
                r = rate
        return r


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _parse(o: dict) -> TermSheet:
    steps = o.get("coupon_steps")
    if steps is None:
        steps = [[o["issue_date"], o.get("coupon_rate", "0")]]
    return TermSheet(
        isin=o["isin"], issue_date=_d(o["issue_date"]), maturity_date=_d(o["maturity_date"]),
        coupon_steps=tuple((_d(a), dec(b)) for a, b in steps),
        frequency=int(o["frequency"]),
        day_count=DayCount(o.get("day_count", "30/360")),
        business_day=BusinessDayConvention(o.get("business_day", "MODIFIED_FOLLOWING")),
        holidays=frozenset(_d(h) for h in o.get("holidays", [])),
        eom=bool(o.get("eom", True)),
        first_coupon_date=_d(o["first_coupon_date"]) if o.get("first_coupon_date") else None,
        amortization=tuple((_d(a), dec(b)) for a, b in o.get("amortization", [])),
        face_value=dec(o.get("face_value", "100")),
        yield_frequency=o.get("yield_frequency"),
    )


def load_termsheets(path: str) -> list[TermSheet]:
    with open(path) as fh:
        raw = json.load(fh, parse_float=Decimal)   # JSON numbers -> Decimal, never binary float
    return [_parse(o) for o in raw]
