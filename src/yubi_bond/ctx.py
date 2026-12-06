"""Decimal context control.

Every public entry point runs inside `exact`, which installs a *fixed* context
(34 digits, round-half-even, traps on invalid/div-by-zero/overflow). Results
therefore never depend on the caller's global decimal context -> deterministic.
Binary floats are rejected at every API boundary (`dec`).
"""
from __future__ import annotations
import functools
from decimal import Context, Decimal, ROUND_HALF_EVEN, InvalidOperation, DivisionByZero, Overflow, localcontext

PREC = 34  # IEEE-754 decimal128 precision
ZERO, ONE, TWO = Decimal(0), Decimal(1), Decimal(2)


def make_context() -> Context:
    return Context(prec=PREC, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                   traps=[InvalidOperation, DivisionByZero, Overflow])


def exact(fn):
    @functools.wraps(fn)
    def wrapper(*a, **k):
        with localcontext(make_context()):
            return fn(*a, **k)
    return wrapper


def dec(x) -> Decimal:
    """Coerce int/str/Decimal to Decimal. Floats are a hard error (silent binary error)."""
    if isinstance(x, float):
        raise TypeError("binary float not allowed in the exact path; pass str/int/Decimal")
    return x if isinstance(x, Decimal) else Decimal(x)


def quantize(x: Decimal, dp: int = 8) -> Decimal:
    """Presentation rounding only (never used internally)."""
    return x.quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_EVEN)
