"""Change-point (homogeneity) tests for annual climate series, numpy only.

Both tests ask "is there a single year after which the mean level shifts?". A real trend also triggers them, so a
detection is evidence of an inhomogeneity only when the break years agree across neighbouring cells or line up
with a known network/processing change (see imd_qc.py for how that is judged).

- Pettitt (1979): rank-based, robust to outliers and skew (suits rainfall).  p ~ 2 exp(-6 K^2 / (n^3 + n^2)).
- SNHT (Alexandersson 1986): standard normal homogeneity test; best at breaks near the series ends.  p comes
  from Monte Carlo simulation of iid normal series of the same length (cached per length).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

import numpy as np

MIN_YEARS = 20


@dataclass(frozen=True)
class Break:
    index: int  # last index of the "before" segment (the shift happens after this position)
    p: float
    shift: float  # mean(after) - mean(before), in the units of the series


def pettitt(x: np.ndarray) -> Break | None:
    """Pettitt change-point test. Returns None if fewer than MIN_YEARS finite values."""
    x = np.asarray(x, dtype=float)
    ok = np.isfinite(x)
    v = x[ok]
    n = len(v)
    if n < MIN_YEARS:
        return None
    sgn = np.sign(v[:, None] - v[None, :])  # sgn[i, j] = sign(x_i - x_j)
    # U_k = sum_{i<=k} sum_{j>k} sign(x_i - x_j)
    csum_rows = np.cumsum(sgn, axis=0)  # sum over i<=k for each j
    u = np.array([csum_rows[k, k + 1 :].sum() for k in range(n - 1)])
    k_best = int(np.argmax(np.abs(u)))
    stat = float(np.abs(u[k_best]))
    p = min(1.0, 2.0 * np.exp(-6.0 * stat**2 / (n**3 + n**2)))
    idx = np.flatnonzero(ok)[k_best]
    return Break(int(idx), float(p), float(v[k_best + 1 :].mean() - v[: k_best + 1].mean()))


def _snht_stat(v: np.ndarray) -> tuple[float, int]:
    z = (v - v.mean()) / v.std(ddof=1)
    n = len(z)
    k = np.arange(1, n)
    cs = np.cumsum(z)[:-1]
    z1 = cs / k
    z2 = (cs[-1] + z[-1] - cs) / (n - k)
    t = k * z1**2 + (n - k) * z2**2
    j = int(np.argmax(t))
    return float(t[j]), j  # break after position j (0-based index of last "before" value)


@cache
def _snht_null(n: int, sims: int = 20000, seed: int = 0) -> np.ndarray:
    """Sorted T0 values of `sims` iid normal series of length n."""
    rng = np.random.default_rng(seed + n)
    z = rng.standard_normal((sims, n))
    z = (z - z.mean(axis=1, keepdims=True)) / z.std(axis=1, ddof=1, keepdims=True)
    k = np.arange(1, n)
    cs = np.cumsum(z, axis=1)
    z1 = cs[:, :-1] / k
    z2 = (cs[:, -1:] - cs[:, :-1]) / (n - k)
    t = (k * z1**2 + (n - k) * z2**2).max(axis=1)
    return np.sort(t)


def snht(x: np.ndarray) -> Break | None:
    """Standard normal homogeneity test with Monte Carlo p-value. None if fewer than MIN_YEARS finite values."""
    x = np.asarray(x, dtype=float)
    ok = np.isfinite(x)
    v = x[ok]
    n = len(v)
    if n < MIN_YEARS or v.std() == 0:
        return None
    t0, j = _snht_stat(v)
    null = _snht_null(n)
    p = float((len(null) - np.searchsorted(null, t0, side="left") + 1) / (len(null) + 1))
    idx = np.flatnonzero(ok)[j]
    return Break(int(idx), p, float(v[j + 1 :].mean() - v[: j + 1].mean()))


def sen_slope(x: np.ndarray) -> float:
    """Theil-Sen slope per step of a series with NaNs ignored (NaN if fewer than MIN_YEARS values)."""
    x = np.asarray(x, dtype=float)
    t = np.arange(len(x), dtype=float)
    ok = np.isfinite(x)
    if ok.sum() < MIN_YEARS:
        return float("nan")
    t, v = t[ok], x[ok]
    i, j = np.triu_indices(len(v), k=1)
    return float(np.median((v[j] - v[i]) / (t[j] - t[i])))


def sen_slope_xy(t: np.ndarray, x: np.ndarray) -> float:
    """Theil-Sen slope of x against t (per unit of t), both finite and of equal length."""
    t = np.asarray(t, dtype=float)
    x = np.asarray(x, dtype=float)
    i, j = np.triu_indices(len(x), k=1)
    return float(np.median((x[j] - x[i]) / (t[j] - t[i])))
