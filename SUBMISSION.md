# Problem 1 – High-Precision Bond Pricing Engine
**Candidate Name:** Aroan Victor
**Institution & Roll Identifier:** Vellore Institute of Technolopgy | 23BCE11619
**GitHub Repository Link:** https://github.com/aroaannn/yubi-challenge
**Target Commit Hash:** 621eae5c9578025251647ea6a9de544f4ecb511e

## 1. Problem Definition
Price fixed-income instruments from term sheets deterministically and to high precision: schedule generation, day-count fractions, business-day rolls, step-up and amortising cash flows, yield↔price conversion, risk (duration, convexity, DV01), curve-based valuation, and price elasticity of demand — at high throughput, with bit-reproducible output.

## 2. Solution Approach
**User flow:** (1) load a validated term sheet (JSON); (2) `prepare(ts, settle)` builds the cash-flow ladder once; (3) price from yield, or solve yield from clean/dirty price; (4) read accrued, duration, convexity, DV01; (5) value off a zero curve / get Z-spread; (6) fit demand elasticity from RFQ fills and derive quotes.
**Trade-offs:** *Decimal(34) as source of truth* (exact, deterministic, ~2.2k prices/s/core) plus a *float64 NumPy path* for bulk (≈260k prices/s) whose parity with the exact path is a tested invariant. Unsupported cases (long first stub, short last stub, ex-coupon) are rejected, not guessed.

## 3. User Interface
CLI plus Python API; JSON in/out (`out/results.json`).

## 4. System Architecture & Technical Approach
**Formulation:** P_dirty(y) = Σ CF_k·(1+y/m)^(−e_k), e_k = w + Σ period-units (ISMA/Excel street convention), w = days(settle→next accrual end)/E. Clean = dirty − accrued. Macaulay = Σ(e_k/m)·PV_k/P; Modified = Mac/(1+y/m); Convexity = Σ PV_k·e_k(e_k+1)/(m²(1+y/m)²)/P; DV01 = ModDur·P·1bp.
**Elasticity:** demand ε = dlnQ/dlnP fitted by exact log-log OLS (with R², stderr) or midpoint arc elasticity; dealer ask via the Lerner rule P = MC·|ε|/(|ε|−1) (MC = model fair value), capped at a configurable markup; bid via monopsony rule. Bond rate-elasticity = −ModDur·y.
**Choices:** maturity-anchored backward schedule (no date drift, EOM-correct); immutable hashable term sheets with `lru_cache` for schedules/cash flows/`Prepared`; regular periods have unit length exactly 1, so discount factors are built by repeated multiplication (one `pow` per evaluation); yield solver = Newton with maintained bracket and bisection fallback (monotone price ⇒ guaranteed convergence); curve = log-linear discount factors, flat-zero extrapolation.

## 5. Invariants, Concurrency & Edge Conditions
**Invariants (all tested, 43 tests):** principal sums to face exactly once; dirty = clean + accrued to 1e-30; price strictly decreasing and convex in yield; yield round-trip error < 1e-25 on 400 seeded random bonds; DV01 = central difference; float path vs Decimal relative error < 1e-11; parallel batch ≡ serial, order preserved; results independent of caller's Decimal context; **bit-identical SHA-256 of results across processes and `PYTHONHASHSEED`s**; binary floats rejected at the API.
**Adversarial cases:** settlement before issue / on final payment; settle on coupon date (accrued 0) and one day before; settlement between accrual end and holiday-shifted payment; month-end/Feb-29 maturities; Modified-Following across month-end; negative yields; unattainable or non-positive prices; yields below −50%·m; bad amortisation dates; off-grid first coupon; ISDA worked example; Excel `PRICE` reference.

## 6. Empirical Benchmarks
**Environment:** Python 3.12.3, NumPy 2.5.4, Linux, **1 vCPU** sandbox, seed 7, 1,000 synthetic bonds (freq 0–12, all six day-counts, 15% amortising, 20% step-up; maturities 1.2–30y).
| Metric | p50 | p95 | p99 |
|---|---|---|---|
| Exact price (µs) | 147 | 2,232 | 6,049 |
| Exact yield solve (µs) | 1,289 | 23,853 | 66,008 |
Exact throughput ≈ 2.2k prices/s/core; schedule+cash-flow preparation 0.2 ms/bond. NumPy bulk: 1M (bond, yield) prices at ≈258k/s; 100k vectorised yield solves ≈9.6k/s. Max parity error vs exact: 1.6e-14 (price, relative), 9.8e-13 (yield).

## 7. Trade-Off Analysis & Scalability Limits
*Exactness vs speed* (Decimal vs float); *memory vs speed* (`Prepared` cache). **At 10× scale:** (a) the bulk path pads every bond to the longest ladder (up to 360 flows for 30y monthly), wasting >10× work — remediation: bucket bonds by ladder length and keep CSR-style ragged arrays; (b) exact solve p99 (66 ms) is dominated by long ladders — remediation: seed Decimal Newton from the float solution (2 iterations instead of ~8) and shard across processes (`price_many`) or services keyed by ISIN; (c) `lru_cache` is per-process — use a shared cache keyed by (term-sheet hash, settle); (d) JSON loading — switch to columnar input. Decimal `**` with fractional exponents is not guaranteed correctly rounded across builds; the Docker pin mitigates this.

## 8. AI Assistance Audit Log
**Tools:** Claude (Anthropic) for scaffolding, code and tests. **Flaws found and fixed:**
1. *Solver domain too wide:* the first bracket lower bound (−0.999999·m) accepted a price of 1e6 by returning a yield ≈ −199%. Tests flagged "DID NOT RAISE". Fix: bound the discount base ≥ 0.5 per period and document the domain.
2. *Exact-zero variance test:* `sxx == 0` failed for identical prices because the mean of identical Decimals can differ by 1 ulp. Fix: tolerance threshold.
3. *Test-context bug:* assertion arithmetic ran in the default 28-digit context, producing a false 4.7e-27 identity failure; the engine was right. Fix: tests use the engine's context.
