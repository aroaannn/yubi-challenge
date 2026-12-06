"""Day-count conventions. All results are Decimal; no float ever enters."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
from enum import Enum
from .dates import is_month_end, is_leap


class DayCount(str, Enum):
    THIRTY_360_US = "30/360"          # US / Bond basis (SIFMA, incl. Feb-EOM rules)
    THIRTY_E_360 = "30E/360"          # Eurobond basis
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"     # needs reference (coupon) period


def _is_last_feb(d: date) -> bool:
    return d.month == 2 and is_month_end(d)


def days(dc: DayCount, d1: date, d2: date) -> int:
    """Number of 'days' between d1 and d2 under the convention's counting rule."""
    if dc == DayCount.THIRTY_360_US:
        D1, D2 = d1.day, d2.day
        if _is_last_feb(d1) and _is_last_feb(d2):
            D2 = 30
        if _is_last_feb(d1):
            D1 = 30
        if D2 == 31 and D1 >= 30:
            D2 = 30
        if D1 == 31:
            D1 = 30
        return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (D2 - D1)
    if dc == DayCount.THIRTY_E_360:
        D1, D2 = min(d1.day, 30), min(d2.day, 30)
        return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (D2 - D1)
    return (d2 - d1).days


def year_fraction(dc: DayCount, d1: date, d2: date, ref_start: date | None = None,
                  ref_end: date | None = None, freq: int | None = None) -> Decimal:
    if d1 == d2:
        return Decimal(0)
    if d2 < d1:
        return -year_fraction(dc, d2, d1, ref_start, ref_end, freq)
    n = days(dc, d1, d2)
    if dc in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.ACT_360):
        return Decimal(n) / Decimal(360)
    if dc == DayCount.ACT_365F:
        return Decimal(n) / Decimal(365)
    if dc == DayCount.ACT_ACT_ISDA:
        if d1.year == d2.year:
            return Decimal(n) / Decimal(366 if is_leap(d1.year) else 365)
        part1 = (date(d1.year + 1, 1, 1) - d1).days
        part2 = (d2 - date(d2.year, 1, 1)).days
        return (Decimal(part1) / Decimal(366 if is_leap(d1.year) else 365)
                + Decimal(d2.year - d1.year - 1)
                + Decimal(part2) / Decimal(366 if is_leap(d2.year) else 365))
    if dc == DayCount.ACT_ACT_ICMA:
        if ref_start is None or ref_end is None or not freq:
            raise ValueError("ACT/ACT ICMA requires a reference period and frequency")
        return Decimal(n) / (Decimal(freq) * Decimal((ref_end - ref_start).days))
    raise ValueError(dc)
