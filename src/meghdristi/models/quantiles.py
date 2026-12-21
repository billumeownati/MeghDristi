"""Forecast bands: quantiles (P10, P25, P50, P75, P90) of the observed value, scored as distributions.

Methods, all with the same rolling-origin months, embargo and pairs as the point scorecard:

* **climatology**: the empirical quantiles of the standardised anomaly in the training period (no forecast skill; the
  reference every band has to beat);
* **ridge + residual spread**: the ridge MOS forecast plus the training-period quantiles of its own residuals (a plain
  statistical-postprocessing band of fixed width);
* **LightGBM quantile**: one gradient-boosted model per quantile on the same inputs as `mos_ml`, so the band width can
  follow the weather and the place. Run with seen locations ("time") and with whole 10-degree blocks held out
  ("blocked"; the situation for cells without NWP history).

Scores: pinball loss per quantile; the quantile score `QS = 2 * mean(pinball)` over the five levels, a coarse
approximation of CRPS that is cut off at P10-P90 (compare it between methods, not with published CRPS values); skill
against the climatological band; coverage of the central 50% and 80% intervals and the mean 80% width.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from meghdristi.evaluation.metrics import block_indices, diebold_mariano
from meghdristi.evaluation.splits import EMBARGO_DAYS, rolling_origin_months
from meghdristi.models import mos_ml as ML

log = logging.getLogger(__name__)

TAUS = (0.1, 0.25, 0.5, 0.75, 0.9)
METHODS = ("climatology", "ridge_spread", "lgbm_time", "lgbm_blocked", "lgbm_time_cal", "lgbm_blocked_cal")
CAL_DAYS = 90  # newest training days held back to calibrate the band (conformalised quantile regression)
QUANTILE_ROUNDS = 150


def _quantile_params(tau: float) -> dict:
    return {**ML.LGBM_PARAMS, "objective": "quantile", "alpha": tau}


def _fit_quantiles_lgbm(train: pd.DataFrame, y: np.ndarray, test: pd.DataFrame) -> np.ndarray:
    import lightgbm as lgb

    data = lgb.Dataset(train, label=y)
    out = [lgb.train(_quantile_params(t), data, num_boost_round=QUANTILE_ROUNDS).predict(test) for t in TAUS]
    return np.sort(np.stack(out), axis=0)  # no crossing quantiles


def _ridge_spread(train: pd.DataFrame, y: np.ndarray, test: pd.DataFrame) -> np.ndarray:
    from meghdristi.models.baselines import solve_ridge
    from meghdristi.models.nwp import MOS_LAMBDA

    x = ML._ridge_design(train)
    w = solve_ridge(x.T @ x, x.T @ y, MOS_LAMBDA, len(y))
    resid_q = np.quantile(y - x @ w, TAUS)
    return (ML._ridge_design(test) @ w)[None, :] + resid_q[:, None]


def conformal_shift(q_cal: np.ndarray, y_cal: np.ndarray) -> np.ndarray:
    """CQR corrections (n_tau,): the central 80% and 50% intervals widen (or shrink) by the finite-sample quantile of
    how far the calibration observations fell outside them; the median is left alone."""
    shift = np.zeros(len(TAUS))
    for lo, hi, level in ((0, 4, 0.8), (1, 3, 0.5)):
        e = np.maximum(q_cal[lo] - y_cal, y_cal - q_cal[hi])
        k = min(1.0, level * (1.0 + 1.0 / len(e)))
        c = float(np.quantile(e, k))
        shift[lo], shift[hi] = -c, c
    return shift


def run_quantile_cv(table: ML.MosTable, dates: pd.DatetimeIndex, lead: int, first: str, last: str, rain: bool):
    """Predicted quantiles per method, each (n_tau, days, locations), on the original units."""
    n_days, n_loc = table.shape
    out = {m: np.full((len(TAUS), n_days, n_loc), np.nan, dtype=np.float32) for m in METHODS}
    feats = table.features
    ok = np.isfinite(table.z_obs) & np.isfinite(feats[["z_nwp", "z_src"]]).all(axis=1).to_numpy()
    usable = np.isfinite(feats["z_nwp"].to_numpy()) & np.isfinite(feats["z_src"].to_numpy())

    def store(method: str, rows: np.ndarray, zq: np.ndarray) -> None:
        pred = table.clim[rows][None, :] + zq * table.sigma[rows][None, :]
        pred = np.maximum(pred, 0.0) if rain else pred
        out[method][:, table.day[rows], table.loc[rows]] = np.sort(pred, axis=0)

    for _m, train_days, test_days in rolling_origin_months(dates, first, last, lead, EMBARGO_DAYS):
        tr = np.flatnonzero(train_days[table.day] & ok)
        te = np.flatnonzero(test_days[table.day] & usable)
        if len(tr) < ML.MIN_TRAIN_ROWS or not len(te):
            continue
        y = table.z_obs[tr]
        store("climatology", te, np.broadcast_to(np.quantile(y, TAUS)[:, None], (len(TAUS), len(te))))
        store("ridge_spread", te, _ridge_spread(feats.iloc[tr], y, feats.iloc[te]))
        store("lgbm_time", te, _fit_quantiles_lgbm(feats.iloc[tr], y, feats.iloc[te]))
        # calibrated variant: fit on the older part of the training period, calibrate on its newest CAL_DAYS
        train_day_ids = np.flatnonzero(train_days)
        cal_days = np.zeros(n_days, bool)
        cal_days[train_day_ids[-CAL_DAYS:]] = True
        fit_days = np.zeros(n_days, bool)
        fit_days[train_day_ids[: max(len(train_day_ids) - CAL_DAYS - lead - EMBARGO_DAYS, 0)]] = True
        fit_rows, cal_rows = tr[fit_days[table.day[tr]]], tr[cal_days[table.day[tr]]]
        have_cal = len(fit_rows) >= ML.MIN_TRAIN_ROWS and len(cal_rows) > 0
        if have_cal:
            both = _fit_quantiles_lgbm(
                feats.iloc[fit_rows], table.z_obs[fit_rows], feats.iloc[np.concatenate([cal_rows, te])]
            )
            q_cal, q_te = both[:, : len(cal_rows)], both[:, len(cal_rows) :]
            store("lgbm_time_cal", te, q_te + conformal_shift(q_cal, table.z_obs[cal_rows])[:, None])
        for b in np.unique(table.block[te]):
            te_b = te[table.block[te] == b]
            tr_b = tr[table.block[tr] != b]
            if len(tr_b) >= ML.MIN_TRAIN_ROWS:
                store("lgbm_blocked", te_b, _fit_quantiles_lgbm(feats.iloc[tr_b], table.z_obs[tr_b], feats.iloc[te_b]))
            fit_b = fit_rows[table.block[fit_rows] != b]
            cal_b = cal_rows[table.block[cal_rows] != b]
            if have_cal and len(fit_b) >= ML.MIN_TRAIN_ROWS and len(cal_b):
                both = _fit_quantiles_lgbm(
                    feats.iloc[fit_b], table.z_obs[fit_b], feats.iloc[np.concatenate([cal_b, te_b])]
                )
                q_cal, q_te = both[:, : len(cal_b)], both[:, len(cal_b) :]
                store("lgbm_blocked_cal", te_b, q_te + conformal_shift(q_cal, table.z_obs[cal_b])[:, None])
    return out


@dataclass
class DayLoss:
    """Per-day sums so that bootstrap resamples of days give exact ratios of sums."""

    pin_sum: np.ndarray  # (n_tau, days)
    n: np.ndarray  # (days,)
    cover50: np.ndarray
    cover80: np.ndarray
    width80: np.ndarray


def day_losses(q: np.ndarray, obs: np.ndarray, valid: np.ndarray) -> DayLoss:
    taus = np.asarray(TAUS)[:, None, None]
    diff = obs[None] - q
    pin = np.where(diff >= 0, taus * diff, (taus - 1.0) * diff)
    v = valid[None]
    pin_sum = np.where(v, pin, 0.0).sum(axis=2)
    return DayLoss(
        pin_sum=pin_sum,
        n=valid.sum(axis=1).astype(float),
        cover50=(valid & (obs >= q[1]) & (obs <= q[3])).sum(axis=1).astype(float),
        cover80=(valid & (obs >= q[0]) & (obs <= q[4])).sum(axis=1).astype(float),
        width80=np.where(valid, q[4] - q[0], 0.0).sum(axis=1),
    )


def quantile_score(d: DayLoss, idx: np.ndarray | None = None) -> float:
    sel = slice(None) if idx is None else idx
    return float(2.0 * d.pin_sum[:, sel].sum() / (len(TAUS) * d.n[sel].sum()))


def _ci(fn, d: DayLoss, ref: DayLoss | None, n_boot: int = 400, block: int = 14) -> tuple[float, float, float]:
    est = fn(d, ref, None)
    rng = np.random.default_rng(0)
    vals = [fn(d, ref, block_indices(len(d.n), rng, block)) for _ in range(n_boot)]
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(est), float(lo), float(hi)


def _skill(d: DayLoss, ref: DayLoss | None, idx) -> float:
    return 1.0 - quantile_score(d, idx) / quantile_score(ref, idx)


def score_setup(su: ML.Setup, preds: dict[str, np.ndarray]) -> tuple[list[dict], list[dict]]:
    valid = np.isfinite(su.obs) & su.window[:, None]
    if not su.rain:
        valid &= su.low
    for p in preds.values():
        valid &= np.isfinite(p[0])
    losses = {m: day_losses(p, su.obs, valid) for m, p in preds.items()}
    ref = losses["climatology"]
    rows, tests = [], []
    for m, d in losses.items():
        skill = _ci(_skill, d, ref) if m != "climatology" else (0.0, np.nan, np.nan)
        rows.append(
            {
                "variable": su.variable, "lead": su.lead, "method": m, "n_pairs": int(d.n.sum()),
                "qs": quantile_score(d), "qs_skill_vs_clim": skill[0], "skill_lo": skill[1], "skill_hi": skill[2],
                "coverage50": d.cover50.sum() / d.n.sum(), "coverage80": d.cover80.sum() / d.n.sum(),
                "width80": d.width80.sum() / d.n.sum(),
                "pinball_p10": d.pin_sum[0].sum() / d.n.sum(), "pinball_p50": d.pin_sum[2].sum() / d.n.sum(),
                "pinball_p90": d.pin_sum[4].sum() / d.n.sum(),
            }
        )  # fmt: skip
    day_qs = {m: 2.0 * d.pin_sum.mean(axis=0) / np.maximum(d.n, 1) for m, d in losses.items()}
    keep = d_ok = losses["climatology"].n > 0
    for a, b in (
        ("lgbm_time", "ridge_spread"),
        ("lgbm_time_cal", "ridge_spread"),
        ("lgbm_blocked_cal", "ridge_spread"),
        ("lgbm_blocked_cal", "climatology"),
    ):
        stat, p = diebold_mariano(day_qs[a][keep], day_qs[b][keep], su.lead)
        tests.append(
            {"variable": su.variable, "lead": su.lead, "model_a": a, "model_b": b, "dm_stat": stat, "p_value": p}
        )
    del d_ok
    return rows, tests


def run_quantiles(
    leads: tuple[int, ...] = (1, 3, 5, 7), variables: tuple[str, ...] = ("rain", "tmax", "tmin")
) -> tuple[pd.DataFrame, pd.DataFrame]:
    from meghdristi.models.scorecard import WINDOW

    rows, tests = [], []
    for su in ML.iter_setups(leads, variables, WINDOW):
        preds = run_quantile_cv(su.table, su.nwp.dates, su.lead, WINDOW[0][:7], WINDOW[1][:7], su.rain)
        r, t = score_setup(su, preds)
        rows += r
        tests += t
        log.info("%s lead %d done", su.variable, su.lead)
    return pd.DataFrame(rows), pd.DataFrame(tests)
