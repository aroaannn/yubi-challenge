from __future__ import annotations
import calendar
from datetime import date


def is_month_end(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def add_months(d: date, n: int, eom: bool = False) -> date:
    """Add n months. Day is clamped to the target month; with eom=True a
    month-end anchor stays on month-end (30-Jun + 6m -> 31-Dec)."""
    idx = d.year * 12 + (d.month - 1) + n
    y, m = divmod(idx, 12)
    m += 1
    last = calendar.monthrange(y, m)[1]
    if eom and is_month_end(d):
        return date(y, m, last)
    return date(y, m, min(d.day, last))


def is_leap(y: int) -> bool:
    return calendar.isleap(y)
