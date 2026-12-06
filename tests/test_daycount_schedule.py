from datetime import date
from decimal import Decimal as D
import pytest
from yubi_bond.daycount import DayCount, days, year_fraction
from yubi_bond.dates import add_months
from yubi_bond.calendar_ import Calendar, BusinessDayConvention as B
from yubi_bond.schedule import generate_periods
from yubi_bond.cashflows import build_cashflows
from conftest import mk


def test_30_360_us_feb_rules():
    assert days(DayCount.THIRTY_360_US, date(2007, 1, 31), date(2007, 2, 28)) == 28
    assert days(DayCount.THIRTY_360_US, date(2007, 2, 28), date(2008, 2, 29)) == 360   # both last-Feb
    assert days(DayCount.THIRTY_360_US, date(2007, 1, 30), date(2007, 3, 31)) == 60


def test_30e_360():
    assert days(DayCount.THIRTY_E_360, date(2007, 1, 31), date(2007, 3, 31)) == 60


def test_act_act_isda_reference_value():          # ISDA 2006 definitions worked example
    yf = year_fraction(DayCount.ACT_ACT_ISDA, date(2003, 11, 1), date(2004, 5, 1))
    assert abs(yf - D("0.497724380567")) < D("1e-12")


def test_act_act_icma_regular_period_is_exactly_one_over_f():
    yf = year_fraction(DayCount.ACT_ACT_ICMA, date(2020, 1, 15), date(2020, 7, 15), date(2020, 1, 15), date(2020, 7, 15), 2)
    assert yf == D(1) / 2


def test_icma_requires_reference():
    with pytest.raises(ValueError):
        year_fraction(DayCount.ACT_ACT_ICMA, date(2020, 1, 1), date(2020, 2, 1))


def test_add_months_eom_and_clamp():
    assert add_months(date(2020, 8, 31), 6, eom=True) == date(2021, 2, 28)
    assert add_months(date(2020, 8, 31), 6, eom=False) == date(2021, 2, 28)
    assert add_months(date(2021, 2, 28), 6, eom=True) == date(2021, 8, 31)
    assert add_months(date(2021, 2, 28), 6, eom=False) == date(2021, 8, 28)


def test_modified_following_never_crosses_month():
    cal = Calendar()
    d = date(2026, 10, 31)  # Saturday
    assert cal.adjust(d, B.FOLLOWING) == date(2026, 11, 2)
    assert cal.adjust(d, B.MODIFIED_FOLLOWING) == date(2026, 10, 30)
    assert cal.adjust(d, B.PRECEDING) == date(2026, 10, 30)


def test_holiday_roll():
    cal = Calendar(holidays=frozenset({date(2026, 1, 26)}))  # Monday
    assert cal.adjust(date(2026, 1, 26), B.FOLLOWING) == date(2026, 1, 27)


def test_schedule_backward_anchored_and_complete():
    ts = mk()
    ps = generate_periods(ts)
    assert len(ps) == 20 and ps[0].start == ts.issue_date and ps[-1].end == ts.maturity_date
    assert all(a.end == b.start for a, b in zip(ps, ps[1:]))


def test_short_first_stub_and_leap_eom():
    ts = mk(issue="2026-01-10", maturity="2032-02-29", freq=2, eom=True)
    ps = generate_periods(ts)
    assert not ps[0].regular and ps[0].start == date(2026, 1, 10) and ps[0].end == date(2026, 2, 28)
    assert ps[-1].end == date(2032, 2, 29) and ps[-2].end == date(2031, 8, 31)


def test_first_coupon_off_grid_rejected():
    with pytest.raises(ValueError):
        generate_periods(mk(first_coupon_date=date(2008, 3, 3)))


def test_amortization_principal_sums_to_face():
    ts = mk(maturity="2013-11-15", amortization=((date(2010, 11, 15), D("0.25")), (date(2011, 11, 15), D("0.25"))))
    cfs = build_cashflows(ts)
    assert sum(c.principal for c in cfs) == D(100)
    assert cfs[-1].principal == D(50)


def test_bad_amortization_dates_rejected():
    with pytest.raises(ValueError):
        build_cashflows(mk(maturity="2013-11-15", amortization=((date(2010, 11, 16), D("0.25")),)))
