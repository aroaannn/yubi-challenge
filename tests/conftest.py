from datetime import date
from decimal import Decimal as D
import pytest
from yubi_bond.termsheet import TermSheet, DayCount, BusinessDayConvention


def mk(issue="2007-11-15", maturity="2017-11-15", rate="0.0575", freq=2, dc=DayCount.THIRTY_360_US,
       bdc=BusinessDayConvention.UNADJUSTED, **kw):
    i = date.fromisoformat(issue)
    return TermSheet("T", i, date.fromisoformat(maturity), ((i, D(rate)),), freq, dc, bdc, **kw)


@pytest.fixture
def excel_bond():
    return mk()
