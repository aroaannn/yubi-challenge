from datetime import date
from decimal import Decimal as D
import pytest
from decimal import localcontext
from yubi_bond.ctx import make_context
from yubi_bond.pricing import prepare, price_from_yield, yield_from_price, YieldNotFound
from yubi_bond.daycount import DayCount
from conftest import mk


def test_matches_excel_PRICE_reference(excel_bond):
    # Excel docs: PRICE(2008-02-15, 2017-11-15, 5.75%, 6.5%, 100, 2, 0) = 94.63436162
    r = price_from_yield(prepare(excel_bond, date(2008, 2, 15)), D("0.065"))
    assert abs(r.clean - D("94.63436162")) < D("1e-8")
    assert r.accrued == D("1.4375")


def test_par_bond_on_coupon_date(excel_bond):
    r = price_from_yield(prepare(excel_bond, date(2012, 5, 15)), D("0.0575"))
    assert r.clean == pytest.approx(D(100), abs=D("1e-25")) and r.accrued == 0


def test_dirty_equals_clean_plus_accrued(excel_bond):
    r = price_from_yield(prepare(excel_bond, date(2009, 3, 3)), D("0.07"))
    with localcontext(make_context()):                           # test arithmetic must use the engine's precision too
        assert abs(r.dirty - (r.clean + r.accrued)) < D("1e-30")


def test_roundtrip_is_exact_to_1e_25(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    for y in ("-0.02", "0", "0.0001", "0.0575", "0.2", "1.5"):
        assert abs(yield_from_price(p, price_from_yield(p, D(y)).clean).ytm - D(y)) < D("1e-25")


def test_price_strictly_decreasing_convex_in_yield(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    ps = [price_from_yield(p, D(i) / 1000).clean for i in range(-10, 150, 5)]
    assert all(a > b for a, b in zip(ps, ps[1:]))
    assert all(price_from_yield(p, D(i) / 1000).convexity > 0 for i in range(0, 100, 10))


def test_dv01_matches_central_difference(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    y, h = D("0.06"), D("0.0001")
    fd = (price_from_yield(p, y - h).dirty - price_from_yield(p, y + h).dirty) / 2
    assert abs(fd - price_from_yield(p, y).dv01) / fd < D("1e-4")


def test_zero_coupon_closed_form():
    ts = mk(issue="2026-03-01", maturity="2027-03-01", rate="0", freq=0, dc=DayCount.ACT_365F, yield_frequency=1)
    r = price_from_yield(prepare(ts, date(2026, 12, 7)), D("0.064"))
    t = D(84) / D(365)
    assert abs(r.clean - 100 / (D("1.064") ** t)) < D("1e-25") and r.accrued == 0
    assert abs(r.macaulay - t) < D("1e-25")


def test_step_up_coupon_applied():
    i = date(2020, 1, 15)
    from yubi_bond.termsheet import TermSheet, BusinessDayConvention
    ts = TermSheet("S", i, date(2023, 1, 15), ((i, D("0.04")), (date(2021, 1, 15), D("0.06"))), 2,
                   DayCount.THIRTY_360_US, BusinessDayConvention.UNADJUSTED)
    from yubi_bond.cashflows import build_cashflows
    assert [c.coupon for c in build_cashflows(ts)] == [D(2)] * 2 + [D(3)] * 4


def test_negative_yield_supported(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    assert price_from_yield(p, D("-0.01")).clean > 100


# ---------------- adversarial / edge ----------------
def test_float_inputs_rejected(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    with pytest.raises(TypeError):
        price_from_yield(p, 0.065)
    with pytest.raises(TypeError):
        yield_from_price(p, 99.5)


def test_settlement_bounds(excel_bond):
    with pytest.raises(ValueError):
        prepare(excel_bond, date(2007, 11, 14))     # before issue
    with pytest.raises(ValueError):
        prepare(excel_bond, date(2017, 11, 15))     # on final payment


def test_unreachable_or_invalid_prices(excel_bond):
    p = prepare(excel_bond, date(2009, 3, 3))
    for bad in ("-5", "-1.725", "1e15"):
        with pytest.raises(YieldNotFound):
            yield_from_price(p, D(bad))
    with pytest.raises(YieldNotFound):
        yield_from_price(p, D("0"), kind="dirty")
    with pytest.raises(YieldNotFound):
        price_from_yield(p, D("-2.5"))                # below -fy -> base <= 0


def test_one_day_before_coupon_accrues_almost_full(excel_bond):
    r = price_from_yield(prepare(excel_bond, date(2009, 5, 14)), D("0.06"))
    assert D("2.85") < r.accrued < D("2.875")


def test_settle_in_holiday_gap_between_accrual_end_and_payment():
    from yubi_bond.calendar_ import BusinessDayConvention as B
    ts = mk(maturity="2010-11-15", bdc=B.FOLLOWING)          # 2009-05-15 is a Friday; use a Saturday coupon
    ts = mk(issue="2007-11-17", maturity="2010-11-17", bdc=B.FOLLOWING)   # 2008-11-17 Mon; 2009-05-17 is Sunday -> pays 18th
    r = price_from_yield(prepare(ts, date(2009, 5, 17)), D("0.06"))
    assert r.accrued == ts.face_value * D("0.0575") / 2      # coupon fully earned, not yet paid
    assert r.dirty > 0


def test_context_independence(excel_bond):
    import decimal
    p = prepare(excel_bond, date(2009, 3, 3))
    a = price_from_yield(p, D("0.0612345"))
    with decimal.localcontext() as c:
        c.prec, c.rounding = 5, decimal.ROUND_DOWN
        b = price_from_yield(p, D("0.0612345"))
    assert a == b
