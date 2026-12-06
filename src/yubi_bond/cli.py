"""`python -m yubi_bond.cli run` : end-to-end demo + benchmark in well under 3 minutes."""
from __future__ import annotations
import argparse, hashlib, json, os, sys
from datetime import date
from decimal import Decimal

from . import bench
from .curve import load_curve, price_from_curve, z_spread
from .ctx import quantize
from .elasticity import arc_elasticity, bid_quote, fit_constant_elasticity, markup_quote, rate_elasticity
from .pricing import prepare, price_from_yield, yield_from_price
from .termsheet import load_termsheets

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETTLE = date(2026, 12, 7)
YIELDS = {  # per-bond sample quoted yields
    "SAMPLE-GSEC-2033": "0.0690", "SAMPLE-NCD-2030": "0.0950", "SAMPLE-UST-2034": "0.0425",
    "SAMPLE-EUR-2029": "0.0310", "SAMPLE-STEPUP-2028": "0.0980", "SAMPLE-AMORT-2031": "0.0880",
    "SAMPLE-ZERO-2027": "0.0640", "SAMPLE-STUB-2032-LEAP": "0.0700",
}


def _q(x, dp=8):
    return str(quantize(x, dp))


def run(data_dir: str, out_dir: str, skip_bench: bool = False) -> dict:
    sheets = load_termsheets(os.path.join(data_dir, "sample_termsheets.json"))
    curve = load_curve(os.path.join(data_dir, "sample_curve.json"))
    rows = []
    print(f"\n== Pricing @ settlement {SETTLE} (per 100 face, exact Decimal path) ==")
    print(f"{'ISIN':<24}{'yield':>8}{'clean':>14}{'accrued':>12}{'ModDur':>9}{'Convex':>10}{'DV01':>10}{'y(round-trip)':>16}{'curve clean':>13}{'Z-spr bp':>10}")
    for ts in sheets:
        prep = prepare(ts, SETTLE)
        y = Decimal(YIELDS[ts.isin])
        r = price_from_yield(prep, y)
        back = yield_from_price(prep, r.clean)
        cv = price_from_curve(prep, curve)
        zs = z_spread(prep, curve, r.clean)
        rows.append({"isin": ts.isin, "yield": str(y), "clean": _q(r.clean), "dirty": _q(r.dirty), "accrued": _q(r.accrued),
                     "mod_duration": _q(r.modified, 6), "convexity": _q(r.convexity, 6), "dv01": _q(r.dv01, 8),
                     "yield_roundtrip_abs_err": f"{abs(back.ytm - y):.2E}",
                     "curve_clean": _q(cv.clean), "z_spread_bp": _q(zs * 10000, 4),
                     "rate_elasticity": _q(rate_elasticity(r), 6)})
        print(f"{ts.isin:<24}{str(y):>8}{_q(r.clean,6):>14}{_q(r.accrued,6):>12}{_q(r.modified,4):>9}{_q(r.convexity,3):>10}{_q(r.dv01,5):>10}{abs(back.ytm-y):>16.1E}{_q(cv.clean,6):>13}{_q(zs*10000,2):>10}")

    # --- price elasticity of demand: fit from (deterministic) RFQ fills, then quote ---
    prices = [Decimal(p) for p in ("99.20", "99.45", "99.70", "99.95", "100.20", "100.45", "100.70")]
    quantities = [(Decimal(1000) * (p / Decimal(100)) ** Decimal("-45")).quantize(Decimal("0.01")) for p in prices]
    fit = fit_constant_elasticity(prices, quantities)
    arc = arc_elasticity(prices[0], quantities[0], prices[-1], quantities[-1])
    fair = price_from_yield(prepare(sheets[0], SETTLE), Decimal(YIELDS[sheets[0].isin])).clean
    ask = markup_quote(fair, fit.epsilon, "0.01")
    bid = bid_quote(fair, "30", "0.01")
    el = {"fitted_elasticity": _q(fit.epsilon, 4), "r2": _q(fit.r2, 6), "stderr": f"{fit.stderr:.2E}", "arc_elasticity": _q(arc, 4),
          "fair_clean": _q(fair, 6), "ask_lerner_capped": _q(ask, 6), "bid": _q(bid, 6)}
    print("\n== Price elasticity of demand ==")
    print(json.dumps(el, indent=2))

    out = {"settle": str(SETTLE), "bonds": rows, "elasticity": el}
    digest = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()
    print(f"\nDeterminism fingerprint (sha256 of results above): {digest}")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "results.json"), "w") as fh:
        json.dump({**out, "sha256": digest}, fh, indent=2, sort_keys=True)
    if not skip_bench:
        print("\n== Benchmark (seeded synthetic book) ==")
        b = bench.run()
        print(json.dumps(b, indent=2))
        with open(os.path.join(out_dir, "bench.json"), "w") as fh:
            json.dump(b, fh, indent=2)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="yubi_bond")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--data", default=os.path.join(ROOT, "data"))
    r.add_argument("--out", default=os.path.join(ROOT, "out"))
    r.add_argument("--no-bench", action="store_true")
    a = ap.parse_args(argv)
    run(a.data, a.out, a.no_bench)


if __name__ == "__main__":
    main()
