"""float64 / NumPy bulk path. Same formulation as the exact path; used for throughput.
Parity with the Decimal reference is *tested* (rel. err < 1e-11), never assumed."""
from __future__ import annotations
import numpy as np
from .pricing import Prepared

_CHUNK = 20000


class FastBook:
    def __init__(self, preps: list[Prepared]):
        B, K = len(preps), max(len(p.cfs) for p in preps)
        self.cf = np.zeros((B, K))
        self.e = np.zeros((B, K))
        for i, p in enumerate(preps):
            n = len(p.cfs)
            self.cf[i, :n] = [float(c) for c in p.cfs]
            self.e[i, :n] = [float(x) for x in p.exps]
        self.fy = np.array([p.fy for p in preps], dtype=float)
        self.accrued = np.array([float(p.accrued) for p in preps])
        self.n = B

    def _idx(self, idx):
        return np.arange(self.n) if idx is None else np.asarray(idx)

    def dirty(self, y, idx=None) -> np.ndarray:
        idx, y = self._idx(idx), np.asarray(y, dtype=float)
        out = np.empty(len(idx))
        for s in range(0, len(idx), _CHUNK):
            sl = slice(s, s + _CHUNK)
            i = idx[sl]
            base = 1.0 + y[sl] / self.fy[i]
            out[sl] = (self.cf[i] * base[:, None] ** (-self.e[i])).sum(axis=1)
        return out

    def clean(self, y, idx=None) -> np.ndarray:
        return self.dirty(y, idx) - self.accrued[self._idx(idx)]

    def modified_duration(self, y, idx=None) -> np.ndarray:
        idx, y = self._idx(idx), np.asarray(y, dtype=float)
        out = np.empty(len(idx))
        for s in range(0, len(idx), _CHUNK):
            sl = slice(s, s + _CHUNK)
            i = idx[sl]
            base = 1.0 + y[sl] / self.fy[i]
            pv = self.cf[i] * base[:, None] ** (-self.e[i])
            mac = (pv * self.e[i]).sum(axis=1) / self.fy[i] / pv.sum(axis=1)
            out[sl] = mac / base
        return out

    def solve_yield(self, clean, idx=None, iters: int = 60, tol: float = 1e-12) -> np.ndarray:
        """Vectorised safeguarded Newton (bracketed). Unreachable prices yield NaN."""
        idx = self._idx(idx)
        target = np.asarray(clean, dtype=float) + self.accrued[idx]
        out = np.empty(len(idx))
        for s in range(0, len(idx), _CHUNK):
            sl = slice(s, s + _CHUNK)
            i, t = idx[sl], target[sl]
            fy = self.fy[i]
            cf, e = self.cf[i], self.e[i]          # gather once per chunk, not per iteration
            lo, hi = -fy * 0.999999, np.full(len(i), 100.0)
            y = np.full(len(i), 0.05)
            for _ in range(iters):
                base = 1.0 + y / fy
                pv = cf * base[:, None] ** (-e)
                p = pv.sum(axis=1)
                dp = -(pv * e).sum(axis=1) / (fy * base)
                err = p - t
                lo = np.where(err > 0, y, lo)
                hi = np.where(err <= 0, y, hi)
                yn = y - err / dp
                bad = ~np.isfinite(yn) | (yn <= lo) | (yn >= hi)
                yn = np.where(bad, 0.5 * (lo + hi), yn)
                done = np.max(np.abs(yn - y)) < tol
                y = yn
                if done:
                    break
            out[sl] = y
        return out
