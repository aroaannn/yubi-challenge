"""Price elasticity of demand (and the bond's own rate-elasticity).

Demand elasticity  e = dlnQ/dlnP  (negative for normal demand). We estimate it from
observed (price, quantity) pairs (RFQ/order-book fills) and use it to set
profit-maximising dealer quotes via the Lerner rule  (P - MC)/P = 1/|e|,
with the model fair value as marginal cost.
"""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal

from .ctx import exact, dec, ZERO, ONE, TWO
from .pricing import PriceResult


@dataclass(frozen=True)
class ElasticityFit:
    epsilon: Decimal
    intercept: Decimal
    r2: Decimal
    stderr: Decimal
    n: int


@exact
def arc_elasticity(p1, q1, p2, q2) -> Decimal:
    """Midpoint (arc) elasticity - symmetric in direction of the price move."""
    p1, q1, p2, q2 = map(dec, (p1, q1, p2, q2))
    if p1 == p2:
        raise ValueError("prices identical")
    return ((q2 - q1) / ((q1 + q2) / TWO)) / ((p2 - p1) / ((p1 + p2) / TWO))


@exact
def fit_constant_elasticity(prices, quantities) -> ElasticityFit:
    """OLS of ln Q on ln P; slope = constant elasticity. Exact Decimal arithmetic."""
    xs = [dec(p).ln() for p in prices]
    ys = [dec(q).ln() for q in quantities]
    n = len(xs)
    if n != len(ys) or n < 3:
        raise ValueError("need >= 3 paired observations")
    mx, my = sum(xs, ZERO) / n, sum(ys, ZERO) / n
    sxx = sum(((x - mx) ** 2 for x in xs), ZERO)
    if sxx < Decimal("1e-30"):   # exact-zero test is unsafe: mean of identical values can differ by 1 ulp
        raise ValueError("no price variation")
    sxy = sum(((x - mx) * (y - my) for x, y in zip(xs, ys)), ZERO)
    syy = sum(((y - my) ** 2 for y in ys), ZERO)
    b = sxy / sxx
    a = my - b * mx
    sse = sum(((y - a - b * x) ** 2 for x, y in zip(xs, ys)), ZERO)
    r2 = ONE if syy == 0 else ONE - sse / syy
    se = (sse / (n - 2) / sxx).sqrt()
    return ElasticityFit(b, a, r2, se, n)


@exact
def markup_quote(model_price, epsilon, max_markup="0.02") -> Decimal:
    """Sell-side quote: Lerner price MC*|e|/(|e|-1), capped at MC*(1+max_markup).
    If demand is inelastic (|e| <= 1) revenue rises with price without bound -> use the cap."""
    mc, e = dec(model_price), abs(dec(epsilon))
    cap = mc * (ONE + dec(max_markup))
    if e <= ONE:
        return cap
    return min(mc * e / (e - ONE), cap)


@exact
def bid_quote(model_price, supply_elasticity, max_discount="0.02") -> Decimal:
    """Buy-side (monopsony) quote: v * h/(1+h), floored at v*(1-max_discount)."""
    v, h = dec(model_price), abs(dec(supply_elasticity))
    return max(v * h / (ONE + h), v * (ONE - dec(max_discount)))


@exact
def rate_elasticity(res: PriceResult) -> Decimal:
    """Elasticity of dirty price to the yield level: dlnP/dlny = -ModDur * y."""
    return -res.modified * res.ytm
