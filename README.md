# Yubi Challenge — Problem 1: High-Precision Bond Pricing Engine

Deterministic bond pricing in exact decimal arithmetic (34 digits, round-half-even), with a
validated float64/NumPy bulk path for throughput.

## One command
```bash
make run          # or:  docker build -t yubi-bond . && docker run --rm yubi-bond
```
Runs end-to-end on `data/` samples in ~1 minute: prices 8 term sheets (clean/dirty/accrued, YTM round-trip,
modified duration, convexity, DV01), curve pricing + Z-spread, price-elasticity of demand fit & quotes,
a SHA-256 determinism fingerprint, and the benchmark. Output → stdout and `out/results.json`, `out/bench.json`.
Tests: `make test` (43 tests, ~4 s).

## Architecture
```
TermSheet (validated, immutable, hashable)
   │  schedule.py   backward, maturity-anchored coupon grid; EOM; stubs; business-day adjusted pay dates
   ▼  cashflows.py  coupon = face·rate·outstanding·yearfrac(day-count); step-ups; amortisation; lru_cache
CashFlow ladder ──► pricing.prepare(ts, settle) ─► Prepared  (accrued, cash amounts, exponents e_k)
                         │                               │
          pricing.py: price_from_yield /          fast.py: FastBook (NumPy, float64) bulk price / solve
          yield_from_price (safeguarded Newton)         batch.py: order-preserving process pool
          curve.py: ZeroCurve, curve price, Z-spread    elasticity.py: demand elasticity, Lerner quotes
```
| Module | Role |
|---|---|
| `ctx.py` | fixed Decimal context per call (independent of caller's), floats rejected at API boundary |
| `daycount.py` | 30/360 US (incl. Feb rules), 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA |
| `calendar_.py` | Following / Modified Following / Preceding / Unadjusted; holidays are *inputs* |
| `termsheet.py` | validation + JSON loader (JSON numbers parsed straight to `Decimal`) |
| `synthetic.py` | seeded random term-sheet generator for stress tests & benchmarks |

## Term-sheet JSON
`isin, issue_date, maturity_date, coupon_rate | coupon_steps, frequency (0=zero), day_count, business_day,
holidays[], eom, first_coupon_date, amortization[[period_end, fraction_of_original_face]], face_value, yield_frequency`.
See `data/sample_termsheets.json`. Library use:
```python
from yubi_bond import *; from datetime import date; from decimal import Decimal as D
ts = load_termsheets("data/sample_termsheets.json")[0]
prep = prepare(ts, date(2026, 12, 7))
r = price_from_yield(prep, D("0.069"));  y = yield_from_price(prep, r.clean).ytm
```

## Conventions / limits (explicit)
* Quoted prices are per `face_value`; exponent `e_k = w + Σ period-units` (ISMA/Excel street convention),
  `w = days(settle→next accrual end)/E`; verified against Excel `PRICE` (94.63436162).
* Accrual periods are unadjusted; payments are business-day adjusted. No ex-coupon periods. Long first stubs and short
  last stubs are rejected with an error rather than guessed.
* Sample data are illustrative, not market data. Sample curve/yields intentionally mix currencies' conventions.
