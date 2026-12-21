"""Verification metrics from per-day sufficient statistics, with block-bootstrap confidence intervals.

Every score is a ratio of sums over (day, point) pairs. Summing per day first (`DayStats`) lets the bootstrap
resample whole blocks of days cheaply: forecast errors on neighbouring days and on neighbouring cells are correlated,
so the unit that is resampled is a block of consecutive days, never an individual pair.

Conventions
* `pred`, `obs`, `clim` are float arrays of shape (days, points); a pair is used only where all three are finite
  (callers pass one shared mask so that every model is scored on exactly the same pairs).
* Anomaly correlation (ACC) is the pooled, uncentred correlation of (pred - clim) and (obs - clim).
* MSE skill score: MSESS = 1 - MSE / MSE_ref (1 is perfect, 0 equals the reference, negative is worse).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BLOCK_DAYS = 14
RAIN_THRESHOLDS_MM = (2.5, 15.6, 64.5)  # IMD: rain, moderate, heavy (lower bounds)


@dataclass
class DayStats:
    """Per-day sums over all points: count, error, absolute error, squared error and the ACC terms."""

    n: np.ndarray
    err: np.ndarray
    abs_err: np.ndarray
    sq_err: np.ndarray
    pa_oa: np.ndarray  # sum of (pred - clim) * (obs - clim)
    pa_pa: np.ndarray
    oa_oa: np.ndarray

    def take(self, idx: np.ndarray) -> DayStats:
        return DayStats(*(getattr(self, f)[idx] for f in self.__dataclass_fields__))


def day_stats(pred: np.ndarray, obs: np.ndarray, clim: np.ndarray, valid: np.ndarray | None = None) -> DayStats:
    ok = np.isfinite(pred) & np.isfinite(obs) & np.isfinite(clim)
    if valid is not None:
        ok &= valid
    p = np.where(ok, pred, 0.0).astype(np.float64)
    o = np.where(ok, obs, 0.0).astype(np.float64)
    c = np.where(ok, clim, 0.0).astype(np.float64)
    e = p - o
    pa, oa = p - c, o - c
    return DayStats(
        n=ok.sum(axis=1).astype(np.float64),
        err=e.sum(axis=1),
        abs_err=np.abs(e).sum(axis=1),
        sq_err=(e * e).sum(axis=1),
        pa_oa=(pa * oa).sum(axis=1),
        pa_pa=(pa * pa).sum(axis=1),
        oa_oa=(oa * oa).sum(axis=1),
    )


def _ratio(num: float, den: float) -> float:
    return float(num / den) if den > 0 else float("nan")


def rmse(s: DayStats) -> float:
    return float(np.sqrt(_ratio(s.sq_err.sum(), s.n.sum())))


def mae(s: DayStats) -> float:
    return _ratio(s.abs_err.sum(), s.n.sum())


def bias(s: DayStats) -> float:
    return _ratio(s.err.sum(), s.n.sum())


def acc(s: DayStats) -> float:
    den = np.sqrt(s.pa_pa.sum() * s.oa_oa.sum())
    return _ratio(s.pa_oa.sum(), den)


def msess(s: DayStats, ref: DayStats) -> float:
    """1 - MSE / MSE_ref on the same pairs."""
    return 1.0 - _ratio(s.sq_err.sum() / max(s.n.sum(), 1), ref.sq_err.sum() / max(ref.n.sum(), 1))


def block_indices(n_days: int, rng: np.random.Generator, block: int = BLOCK_DAYS) -> np.ndarray:
    """One moving-block bootstrap resample of day indices (length n_days)."""
    n_blocks = int(np.ceil(n_days / block))
    starts = rng.integers(0, max(n_days - block + 1, 1), size=n_blocks)
    idx = (starts[:, None] + np.arange(block)[None, :]).ravel()[:n_days]
    return np.minimum(idx, n_days - 1)


def bootstrap_ci(
    fn,
    *stat_args: DayStats,
    n_boot: int = 400,
    block: int = BLOCK_DAYS,
    seed: int = 0,
) -> tuple[float, float, float]:
    """(estimate, 2.5%, 97.5%) of fn(*stats) with the same block resample applied to every DayStats argument."""
    est = float(fn(*stat_args))
    n_days = len(stat_args[0].n)
    if n_days < 2 * block:
        return est, float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    vals = np.empty(n_boot)
    for b in range(n_boot):
        idx = block_indices(n_days, rng, block)
        vals[b] = fn(*(s.take(idx) for s in stat_args))
    lo, hi = np.nanpercentile(vals, [2.5, 97.5])
    return est, float(lo), float(hi)


def diebold_mariano(loss_a: np.ndarray, loss_b: np.ndarray, horizon: int) -> tuple[float, float]:
    """Diebold-Mariano test on per-day losses (e.g. mean squared error per day) of two forecasts.

    H0: equal expected loss. Returns (statistic, two-sided p). The long-run variance uses a Newey-West (Bartlett)
    window of `horizon` - 1 lags plus the Harvey-Leybourne-Newbold small-sample correction. A negative statistic
    means forecast A has the lower loss.
    """
    from scipy import stats  # imported here: scipy is an optional extra and only this test needs it

    d = np.asarray(loss_a, dtype=float) - np.asarray(loss_b, dtype=float)
    d = d[np.isfinite(d)]
    n = len(d)
    if n < 10:
        return float("nan"), float("nan")
    d_bar = d.mean()
    centred = d - d_bar
    lags = max(horizon - 1, 0)
    lrv = float(centred @ centred) / n
    for k in range(1, lags + 1):
        w = 1.0 - k / (lags + 1)
        lrv += 2.0 * w * float(centred[k:] @ centred[:-k]) / n
    if lrv <= 0:
        return float("nan"), float("nan")
    stat = d_bar / np.sqrt(lrv / n)
    hln = np.sqrt((n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n)
    stat *= hln
    p = 2.0 * stats.t.sf(abs(stat), df=n - 1)
    return float(stat), float(p)


@dataclass
class CategoricalStats:
    """Per-day contingency counts for 'at least `threshold`' events."""

    hits: np.ndarray
    misses: np.ndarray
    false_alarms: np.ndarray

    def take(self, idx: np.ndarray) -> CategoricalStats:
        return CategoricalStats(self.hits[idx], self.misses[idx], self.false_alarms[idx])


def categorical_stats(
    pred: np.ndarray, obs: np.ndarray, threshold: float, valid: np.ndarray | None = None
) -> CategoricalStats:
    ok = np.isfinite(pred) & np.isfinite(obs)
    if valid is not None:
        ok &= valid
    p = (pred >= threshold) & ok
    o = (obs >= threshold) & ok
    return CategoricalStats(
        hits=(p & o).sum(axis=1).astype(np.float64),
        misses=(~p & o & ok).sum(axis=1).astype(np.float64),
        false_alarms=(p & ~o & ok).sum(axis=1).astype(np.float64),
    )


def csi(c: CategoricalStats) -> float:
    """Critical success index: hits / (hits + misses + false alarms)."""
    return _ratio(c.hits.sum(), (c.hits + c.misses + c.false_alarms).sum())


def frequency_bias(c: CategoricalStats) -> float:
    """Forecast events / observed events (1 is unbiased)."""
    return _ratio((c.hits + c.false_alarms).sum(), (c.hits + c.misses).sum())
