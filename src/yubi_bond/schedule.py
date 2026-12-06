"""Coupon schedule generation (backward from maturity, anchored -> no date drift)."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from .dates import add_months
from .termsheet import TermSheet


@dataclass(frozen=True)
class Period:
    start: date        # accrual start (unadjusted)
    end: date          # accrual end   (unadjusted)
    pay: date          # business-day adjusted payment date
    ref_start: date    # notional regular period containing this accrual period
    ref_end: date
    regular: bool


@lru_cache(maxsize=4096)
def generate_periods(ts: TermSheet) -> tuple[Period, ...]:
    cal = ts.calendar
    if ts.frequency == 0:
        pay = cal.adjust(ts.maturity_date, ts.business_day)
        return (Period(ts.issue_date, ts.maturity_date, pay, ts.issue_date, ts.maturity_date, True),)

    step = 12 // ts.frequency
    stop = ts.first_coupon_date or ts.issue_date
    grid = [ts.maturity_date]
    k = 1
    while grid[-1] > stop:
        grid.append(add_months(ts.maturity_date, -step * k, ts.eom))
        k += 1
    grid.reverse()  # ascending
    if ts.first_coupon_date is not None:
        if grid[0] != ts.first_coupon_date:
            raise ValueError("first_coupon_date is not on the maturity-anchored coupon grid")
        grid.insert(0, add_months(ts.maturity_date, -step * k, ts.eom))  # quasi start
    if grid[0] > ts.issue_date:
        raise ValueError("long first stub unsupported")
    periods = []
    for i in range(len(grid) - 1):
        s = ts.issue_date if i == 0 and grid[0] < ts.issue_date else grid[i]
        e = grid[i + 1]
        if e <= ts.issue_date:           # grid cell entirely before issue (can occur with first_coupon_date)
            continue
        periods.append(Period(s, e, cal.adjust(e, ts.business_day), grid[i], grid[i + 1],
                              regular=(s == grid[i])))
    return tuple(periods)
