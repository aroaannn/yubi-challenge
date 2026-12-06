from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


@dataclass(frozen=True)
class Calendar:
    """Weekends (Sat/Sun) plus an explicit holiday set supplied by the term sheet.
    No holiday data is hard-coded: holidays are inputs, never assumptions."""
    holidays: frozenset = frozenset()
    weekend_days: tuple = (5, 6)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() not in self.weekend_days and d not in self.holidays

    def adjust(self, d: date, conv: BusinessDayConvention) -> date:
        if conv == BusinessDayConvention.UNADJUSTED or self.is_business_day(d):
            return d
        if conv == BusinessDayConvention.PRECEDING:
            return self._roll(d, -1)
        out = self._roll(d, +1)
        if conv == BusinessDayConvention.MODIFIED_FOLLOWING and out.month != d.month:
            return self._roll(d, -1)
        return out

    def _roll(self, d: date, step: int) -> date:
        for _ in range(60):  # guard against a pathological all-holiday calendar
            d += timedelta(days=step)
            if self.is_business_day(d):
                return d
        raise ValueError("no business day within 60 days; check calendar")
