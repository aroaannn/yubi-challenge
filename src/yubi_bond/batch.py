"""Order-preserving multi-process batch pricing on the exact path."""
from __future__ import annotations
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional

from .pricing import PriceResult, prepare, price_from_yield, yield_from_price
from .termsheet import TermSheet


@dataclass(frozen=True)
class Request:
    ts: TermSheet
    settle: date
    yield_: Optional[Decimal] = None     # exactly one of yield_ / clean
    clean: Optional[Decimal] = None


def solve_one(r: Request) -> PriceResult:
    if (r.yield_ is None) == (r.clean is None):
        raise ValueError("exactly one of yield_/clean must be given")
    prep = prepare(r.ts, r.settle)
    return price_from_yield(prep, r.yield_) if r.yield_ is not None else yield_from_price(prep, r.clean)


def _chunk(rs):
    return [solve_one(r) for r in rs]


def price_many(reqs: list[Request], workers: int | None = None, chunk: int = 32) -> list[PriceResult]:
    workers = workers or os.cpu_count() or 1
    if workers == 1 or len(reqs) <= chunk:
        return _chunk(reqs)
    parts = [reqs[i:i + chunk] for i in range(0, len(reqs), chunk)]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return [x for part in ex.map(_chunk, parts) for x in part]   # map() preserves order
