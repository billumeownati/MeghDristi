"""What number should the rain map show?

The first version showed the median (P50). Daily rain is mostly zero with a long tail, so the median sits well below
the average and the map ran low. Two alternatives estimate the expected amount instead: a squared-error model on the
standardised anomaly ("mean"), and a Tweedie model on millimetres ("tweedie"), which is made for zero-heavy amounts.

The method is chosen on the training period only (each block of months predicted by models that did not see it), and
the months after it are used once, to confirm.
"""

from __future__ import annotations

import gzip
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.evaluation import metrics
from meghdristi.evaluation.splits import EMBARGO_DAYS
from meghdristi.models import mos_ml as ML
from meghdristi.models.operational import (
    FEATURES,
    LAST_TRAIN_DAY,
    LEADS,
    QUANTILE_ROUNDS,
    RAIN_AMOUNT_FILE,
    _quantile_params,
    op_dir,
)
from meghdristi.models.scorecard import WINDOW

log = logging.getLogger(__name__)

TRAIN_END = LAST_TRAIN_DAY
KINDS = ("median", "mean", "tweedie")
SELECT_LEADS = (1, 3, 5)
FOLDS = 6
THRESHOLDS_MM = (2.5, 15.6, 64.5)  # rainy day, moderate, heavy (IMD)
TWEEDIE_POWER = 1.5


def params(kind: str) -> dict:
    if kind == "median":
        return _quantile_params(0.5)
    if kind == "mean":
        return {**ML.LGBM_PARAMS, "objective": "regression"}
    if kind == "tweedie":
        return {**ML.LGBM_PARAMS, "objective": "tweedie", "tweedie_variance_power": TWEEDIE_POWER}
    raise ValueError(f"unknown rain method: {kind}")


def fit(x: pd.DataFrame, z: np.ndarray, clim: np.ndarray, sigma: np.ndarray, kind: str):
    """A booster for one lead. The median and mean models learn the anomaly; Tweedie needs millimetres."""
    import lightgbm as lgb

    y = np.maximum(clim + z * sigma, 0.0) if kind == "tweedie" else z
    return lgb.train(params(kind), lgb.Dataset(x, label=y), num_boost_round=QUANTILE_ROUNDS)


def to_mm(booster, x: pd.DataFrame, clim: np.ndarray, sigma: np.ndarray, kind: str) -> np.ndarray:
    raw = booster.predict(x)
    return np.maximum(raw if kind == "tweedie" else clim + raw * sigma, 0.0)


def held_out(su: ML.Setup, kinds: tuple[str, ...] = KINDS) -> dict[str, np.ndarray]:
    """Out-of-sample (days, locations) predictions in mm over the training period, one block of months at a time."""
    t = su.table
    x = t.features[FEATURES]
    month = su.nwp.dates.to_period("M")
    training = np.asarray(su.nwp.dates <= pd.Timestamp(TRAIN_END))
    out = {k: np.full(t.shape, np.nan) for k in kinds}
    day_index = np.arange(t.shape[0])
    has_input = np.isfinite(x["z_nwp"].to_numpy())
    for block in np.array_split(month[training].unique(), FOLDS):
        test = np.asarray(month.isin(block))
        first, last = np.flatnonzero(test)[[0, -1]]
        near = (day_index >= first - su.lead - EMBARGO_DAYS) & (day_index <= last + EMBARGO_DAYS)
        fit_rows = np.flatnonzero((training & ~near)[t.day] & np.isfinite(t.z_obs) & has_input)
        rows = np.flatnonzero(test[t.day] & has_input)
        for kind in kinds:
            booster = fit(x.iloc[fit_rows], t.z_obs[fit_rows], t.clim[fit_rows], t.sigma[fit_rows], kind)
            out[kind][t.day[rows], t.loc[rows]] = to_mm(booster, x.iloc[rows], t.clim[rows], t.sigma[rows], kind)
    return out


def score(preds: dict[str, np.ndarray], obs: np.ndarray) -> pd.DataFrame:
    """One row per method, all scored on the same place-days."""
    valid = np.isfinite(obs)
    for p in preds.values():
        valid &= np.isfinite(p)
    rows = []
    for name, pred in preds.items():
        d = (pred - obs)[valid]
        row = {"method": name, "n": int(valid.sum()), "bias": float(d.mean()), "mae": float(np.abs(d).mean()),
               "rmse": float(np.sqrt((d**2).mean()))}  # fmt: skip
        for mm in THRESHOLDS_MM:
            c = metrics.categorical_stats(pred, obs, mm, valid)
            row[f"csi_{mm}"] = metrics.csi(c)
            row[f"freq_{mm}"] = metrics.frequency_bias(c)
        rows.append(row)
    return pd.DataFrame(rows)


def select(leads: tuple[int, ...] = SELECT_LEADS) -> pd.DataFrame:
    """Scores of every method, raw ECMWF and climatology on the training period."""
    frames = []
    for su in ML.iter_setups(leads, ("rain",), WINDOW):
        preds = held_out(su)
        training = np.asarray(su.nwp.dates <= pd.Timestamp(TRAIN_END))[:, None]
        preds["raw ECMWF"] = np.maximum(su.nwp.values[("rain", su.lead)], 0.0).astype(float)
        preds["climatology"] = su.clim.astype(float)
        frame = score(preds, np.where(training, su.obs, np.nan))
        frame.insert(0, "lead", su.lead)
        frames.append(frame)
        log.info("lead %d done", su.lead)
    return pd.concat(frames, ignore_index=True)


def train(last_day: str | None = TRAIN_END, out: Path | None = None, truth=None) -> Path:
    """Fit the expected-rainfall model for every lead and save it beside the quantile models.

    `last_day` defaults to the quantile models' last day, so that later months stay unseen by both.
    """
    out = out or op_dir()
    boosters: dict[str, str] = {}
    rows_used: dict[str, int] = {}
    for su in ML.iter_setups(LEADS, ("rain",), WINDOW, truth=truth):
        t = su.table
        x = t.features[FEATURES]
        ok = np.isfinite(t.z_obs) & np.isfinite(x["z_nwp"].to_numpy())
        if last_day is not None:
            ok &= np.asarray(su.nwp.dates <= pd.Timestamp(last_day))[t.day]
        rows = np.flatnonzero(ok)
        booster = fit(x.iloc[rows], t.z_obs[rows], t.clim[rows], t.sigma[rows], "mean")
        boosters[str(su.lead)] = booster.model_to_string()
        rows_used[str(su.lead)] = int(len(rows))
        log.info("rain amount lead %d: %d rows", su.lead, len(rows))
    path = out / RAIN_AMOUNT_FILE
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump({"method": "mean", "last_day": last_day, "rows": rows_used, "boosters": boosters}, f)
    return path
