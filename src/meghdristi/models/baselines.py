"""Statistical baselines that every later model has to beat, for 1-7 day forecasts of daily rain, Tmax and Tmin.

* Climatology: harmonic day-of-year mean per cell, fitted on the training years only.
* Persistence: the last observed day carried forward (observations up to V - lead - OBS_LAG for valid day V).
* Damped persistence: climatology plus the last observed anomaly times a per-cell, per-lead damping factor fitted
  on the training years.
* Ridge with harmonics: one global ridge per variable and lead on standardised anomalies (last day, two days
  back, 7-day mean, and the last-day term modulated by the season), tuned on the validation years.

No model reads anything dated after the forecast issue day, and nothing is fitted outside its training dates.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from meghdristi.evaluation.splits import OBS_LAG, TRAIN, VAL, period_mask

log = logging.getLogger(__name__)

TWO_PI = 2.0 * np.pi
DEFAULT_HARMONICS = {"rain": 4, "tmax": 3, "tmin": 3}
HARMONIC_CANDIDATES = (2, 3, 4, 6)
RIDGE_LAMBDAS = (1.0, 10.0, 100.0, 1_000.0, 10_000.0)
RIDGE_TRAIN_CELLS = 500
CHUNK_CELLS = 1000
MIN_DAYS_PER_CELL = 365  # fewer valid training days than this and a cell gets no climatology


def harmonic_design(dates: pd.DatetimeIndex, k: int) -> np.ndarray:
    """(days, 1 + 2k): intercept plus cos/sin of the first k annual harmonics."""
    phase = TWO_PI * (np.asarray(dates.dayofyear, dtype=float) - 1.0) / 365.25
    cols = [np.ones(len(dates))]
    for h in range(1, k + 1):
        cols += [np.cos(h * phase), np.sin(h * phase)]
    return np.stack(cols, axis=1)


@dataclass
class Climatology:
    """Per-cell harmonic mean of the target, plus the standard deviation of the anomalies (for standardising)."""

    harmonics: int
    non_negative: bool = False
    beta: np.ndarray | None = None  # (cells, 1 + 2k), NaN where the cell has too little data
    sigma: np.ndarray | None = None  # (cells,)

    def fit(self, obs: np.ndarray, dates: pd.DatetimeIndex) -> Climatology:
        """Least squares per cell on the days given (the caller passes training days only)."""
        design = harmonic_design(dates, self.harmonics)
        k = design.shape[1]
        n_cells = obs.shape[1]
        beta = np.full((n_cells, k), np.nan)
        sigma = np.full(n_cells, np.nan)
        for lo in range(0, n_cells, CHUNK_CELLS):
            y = obs[:, lo : lo + CHUNK_CELLS].astype(np.float64)
            ok = np.isfinite(y)
            m = ok.astype(np.float64)
            y0 = np.where(ok, y, 0.0)
            a = np.empty((y.shape[1], k, k))
            for i in range(k):
                for j in range(i, k):
                    a[:, i, j] = a[:, j, i] = (design[:, i] * design[:, j]) @ m
            b = np.stack([design[:, i] @ y0 for i in range(k)], axis=1)
            good = m.sum(axis=0) >= MIN_DAYS_PER_CELL
            a[~good] = np.eye(k)
            sol = np.linalg.solve(a + 1e-9 * np.eye(k), b[..., None])[..., 0]
            sol[~good] = np.nan
            beta[lo : lo + CHUNK_CELLS] = sol
            resid = np.where(ok, y - design @ sol.T, 0.0)
            var = (resid**2).sum(axis=0) / np.maximum(m.sum(axis=0), 1)
            sigma[lo : lo + CHUNK_CELLS] = np.where(good, np.sqrt(var), np.nan)
        self.beta, self.sigma = beta, sigma
        return self

    def predict(self, dates: pd.DatetimeIndex) -> np.ndarray:
        """(days, cells) float32 climatological value on each date."""
        if self.beta is None:
            raise RuntimeError("fit first")
        out = harmonic_design(dates, self.harmonics) @ self.beta.T
        if self.non_negative:
            out = np.maximum(out, 0.0)
        return out.astype(np.float32)


def choose_harmonics(obs: np.ndarray, dates: pd.DatetimeIndex, variable: str) -> int:
    """Number of annual harmonics with the lowest RMSE on the validation years (fitted on the training years)."""
    train, val = period_mask(dates, TRAIN), period_mask(dates, VAL)
    best_k, best = DEFAULT_HARMONICS[variable], np.inf
    for k in HARMONIC_CANDIDATES:
        clim = Climatology(k, non_negative=variable == "rain").fit(obs[train], dates[train])
        pred = clim.predict(dates[val])
        err = np.nanmean((pred - obs[val]) ** 2)
        log.info("%s harmonics=%d validation RMSE %.4f", variable, k, np.sqrt(err))
        if err < best:
            best_k, best = k, err
    return best_k


def source_index(valid_idx: np.ndarray, lead: int) -> np.ndarray:
    """Index of the newest observation usable for valid day V at `lead` (-1 if it would precede the record)."""
    src = valid_idx - (lead + OBS_LAG)
    return np.where(src >= 0, src, -1)


def persistence(obs: np.ndarray, valid_idx: np.ndarray, lead: int) -> np.ndarray:
    """(len(valid_idx), cells): the observation on the last day known at issue time."""
    src = source_index(valid_idx, lead)
    out = np.full((len(valid_idx), obs.shape[1]), np.nan, dtype=np.float32)
    ok = src >= 0
    out[ok] = obs[src[ok]]
    return out


def fit_damping(anom: np.ndarray, train_idx: np.ndarray, lead: int) -> np.ndarray:
    """Per-cell regression-through-origin slope of the anomaly at V on the anomaly at the source day, kept in [0, 1]."""
    src = source_index(train_idx, lead)
    keep = src >= 0
    target, source = anom[train_idx[keep]], anom[src[keep]]
    ok = np.isfinite(target) & np.isfinite(source)
    num = np.where(ok, target * source, 0.0).sum(axis=0, dtype=np.float64)
    den = np.where(ok, source * source, 0.0).sum(axis=0, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        phi = np.where(den > 0, num / den, np.nan)
    return np.clip(phi, 0.0, 1.0)


def damped_persistence(
    clim_all: np.ndarray, anom: np.ndarray, phi: np.ndarray, valid_idx: np.ndarray, lead: int, non_negative: bool
) -> np.ndarray:
    src = source_index(valid_idx, lead)
    out = np.full((len(valid_idx), clim_all.shape[1]), np.nan, dtype=np.float32)
    ok = src >= 0
    out[ok] = clim_all[valid_idx[ok]] + phi * anom[src[ok]]
    return np.maximum(out, 0.0) if non_negative else out


# --- ridge with harmonics ---------------------------------------------------------------------------------------


def rolling_mean_7(anom: np.ndarray) -> np.ndarray:
    """Mean of the anomaly over the 7 days ending on each day (needs at least 4 valid days, else NaN)."""
    ok = np.isfinite(anom)
    cs = np.cumsum(np.where(ok, anom, 0.0), axis=0, dtype=np.float64)
    cn = np.cumsum(ok, axis=0)
    cs = np.vstack([np.zeros((1, anom.shape[1])), cs])
    cn = np.vstack([np.zeros((1, anom.shape[1]), dtype=cn.dtype), cn])
    t = np.arange(1, len(anom) + 1)
    lo = np.maximum(t - 7, 0)
    total, count = cs[t] - cs[lo], cn[t] - cn[lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count >= 4, total / count, np.nan).astype(np.float32)


RIDGE_FEATURES = 12


def ridge_features(
    z: np.ndarray, z7: np.ndarray, valid_idx: np.ndarray, dates: pd.DatetimeIndex, lead: int
) -> np.ndarray:
    """(len(valid_idx), cells, 12) features from standardised anomalies `z` (days, cells) and their 7-day mean `z7`.

    s = V - lead - OBS_LAG is the newest day that is known at issue time.
    """
    src = source_index(valid_idx, lead)
    safe = np.maximum(src, 0)
    phase = TWO_PI * (np.asarray(dates[valid_idx].dayofyear, dtype=float) - 1.0) / 365.25
    h = np.stack([np.cos(phase), np.sin(phase), np.cos(2 * phase), np.sin(2 * phase)], axis=1)  # (days, 4)
    z0 = z[safe]
    z1 = z[np.maximum(safe - 1, 0)]
    z2 = z[np.maximum(safe - 2, 0)]
    m7 = z7[safe]
    feats = np.empty((len(valid_idx), z.shape[1], RIDGE_FEATURES), dtype=np.float32)
    feats[..., 0] = z0
    for i in range(4):
        feats[..., 1 + i] = z0 * h[:, i][:, None]
    feats[..., 5] = z1
    feats[..., 6] = z2
    feats[..., 7] = m7
    for i in range(4):
        feats[..., 8 + i] = h[:, i][:, None]
    # days whose source would precede the record, or sit at the very start (lags 1-2 not available): no forecast
    bad = src < 2
    feats[bad] = np.nan
    return feats


def solve_ridge(xtx: np.ndarray, xty: np.ndarray, lam: float, n: int) -> np.ndarray:
    """Ridge weights from accumulated normal equations; lam is scaled by the sample count n."""
    return np.linalg.solve(xtx + lam * n * 1e-4 * np.eye(len(xtx)), xty)


@dataclass
class RidgeAnomalyModel:
    """Global ridge on standardised anomalies for one variable and one lead."""

    lead: int
    weights: np.ndarray | None = None
    lam: float | None = None
    val_mse: dict[float, float] | None = None

    def fit(
        self,
        z: np.ndarray,
        z7: np.ndarray,
        dates: pd.DatetimeIndex,
        train_idx: np.ndarray,
        val_idx: np.ndarray,
        seed: int = 0,
    ) -> RidgeAnomalyModel:
        rng = np.random.default_rng(seed)
        usable = np.flatnonzero(np.isfinite(z[train_idx]).mean(axis=0) > 0.8)
        cells = np.sort(rng.choice(usable, size=min(RIDGE_TRAIN_CELLS, len(usable)), replace=False))
        val_cells = np.sort(rng.choice(usable, size=min(RIDGE_TRAIN_CELLS, len(usable)), replace=False))

        def design(idx: np.ndarray, cols: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            x = ridge_features(z[:, cols], z7[:, cols], idx, dates, self.lead).reshape(-1, RIDGE_FEATURES)
            y = z[idx][:, cols].reshape(-1)
            ok = np.isfinite(y) & np.isfinite(x).all(axis=1)
            return x[ok].astype(np.float64), y[ok].astype(np.float64)

        x, y = design(train_idx[::2], cells)
        xtx, xty, n = x.T @ x, x.T @ y, len(y)
        xv, yv = design(val_idx[::3], val_cells)
        self.val_mse = {}
        for lam in RIDGE_LAMBDAS:
            w = solve_ridge(xtx, xty, lam, n)
            self.val_mse[lam] = float(np.mean((xv @ w - yv) ** 2))
        self.lam = min(self.val_mse, key=self.val_mse.get)  # type: ignore[arg-type]
        self.weights = solve_ridge(xtx, xty, self.lam, n)
        return self

    def predict(
        self,
        z: np.ndarray,
        z7: np.ndarray,
        sigma: np.ndarray,
        clim_all: np.ndarray,
        dates: pd.DatetimeIndex,
        valid_idx: np.ndarray,
        non_negative: bool,
    ) -> np.ndarray:
        if self.weights is None:
            raise RuntimeError("fit first")
        out = np.empty((len(valid_idx), z.shape[1]), dtype=np.float32)
        for lo in range(0, z.shape[1], CHUNK_CELLS):
            cols = slice(lo, lo + CHUNK_CELLS)
            x = ridge_features(z[:, cols], z7[:, cols], valid_idx, dates, self.lead)
            out[:, cols] = (x @ self.weights.astype(np.float32)) * sigma[cols] + clim_all[valid_idx][:, cols]
        return np.maximum(out, 0.0) if non_negative else out
