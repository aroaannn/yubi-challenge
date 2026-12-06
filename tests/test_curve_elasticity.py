from datetime import date
from decimal import Decimal as D
import pytest
from yubi_bond.curve import ZeroCurve, price_from_curve, z_spread
from yubi_bond.pricing import prepare, price_from_yield, YieldNotFound
from yubi_bond.elasticity import (arc_elasticity, fit_constant_elasticity, markup_quote, bid_quote, rate_elasticity)
from conftest import mk

CURVE = ZeroCurve(date(2026, 12, 7), ((date(2027, 12, 7), D("0.06")), (date(2031, 12, 7), D("0.07"))))


def test_df_at_pillar_and_flat_extrapolation():
    t = D(365) / 365
    assert abs(CURVE.df(date(2027, 12, 7)) - (-D("0.06") * t).exp()) < D("1e-25")
    tt = D((date(2040, 1, 1) - date(2026, 12, 7)).days) / 365
    assert abs(CURVE.ln_df(date(2040, 1, 1)) / tt + D("0.07")) < D("1e-25")


def test_zero_coupon_curve_price_closed_form():
    ts = mk(issue="2026-03-01", maturity="2027-12-07", rate="0", freq=0, yield_frequency=1)
    prep = prepare(ts, date(2026, 12, 7))
    assert abs(price_from_curve(prep, CURVE).dirty - 100 * CURVE.df(date(2027, 12, 7))) < D("1e-25")


def test_z_spread_roundtrip():
    ts = mk(issue="2026-06-15", maturity="2031-06-15", rate="0.07")
    prep = prepare(ts, date(2026, 12, 7))
    for s in ("-0.004", "0", "0.0123", "0.05"):
        clean = price_from_curve(prep, CURVE, s).clean
        assert abs(z_spread(prep, CURVE, clean) - D(s)) < D("1e-20")


def test_curve_validation():
    with pytest.raises(ValueError):
        ZeroCurve(date(2026, 1, 1), ((date(2025, 1, 1), D("0.05")),))


def test_elasticity_recovery_and_r2():
    ps = [D(p) for p in ("98", "99", "100", "101", "102")]
    qs = [D(1000) * (D(100) / p) ** 2 for p in ps]
    f = fit_constant_elasticity(ps, qs)
    assert abs(f.epsilon + 2) < D("1e-25") and f.r2 > D("0.999999999")


def test_arc_elasticity_symmetric():
    assert arc_elasticity("100", "50", "101", "45") == arc_elasticity("101", "45", "100", "50")


def test_lerner_quote_and_caps():
    assert markup_quote("100", "-3", "0.9") == D(150)               # 100*3/2
    assert markup_quote("100", "-3", "0.01") == D("101")            # capped
    assert markup_quote("100", "-0.5", "0.01") == D("101")          # inelastic -> cap
    assert bid_quote("100", "1", "0.9") == D(50)
    assert bid_quote("100", "1", "0.01") == D("99")


def test_rate_elasticity_negative(excel_bond):
    r = price_from_yield(prepare(excel_bond, date(2009, 3, 3)), D("0.06"))
    assert rate_elasticity(r) < 0


def test_elasticity_input_validation():
    with pytest.raises(ValueError):
        fit_constant_elasticity(["100", "100", "100"], ["1", "2", "3"])
    with pytest.raises(ValueError):
        fit_constant_elasticity(["100", "101"], ["1", "2"])
