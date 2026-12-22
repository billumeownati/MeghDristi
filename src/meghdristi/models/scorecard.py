"""Baseline scorecard: climatology, persistence, damped persistence, ridge, raw ECMWF and ridge MOS.

Part A scores the statistical baselines on every land cell over the test years 2022-2025.
Part B scores all models, including raw ECMWF (Open-Meteo Previous Runs) and ridge MOS, at the ~100 NWP locations over
the 12 months August 2024 - July 2025 (the first months are needed to fit MOS). In each table every model is scored on
exactly the same (day, point) pairs. Truth is IMD gridded data. Rain, Tmax and Tmin only: the other targets wait for
the ERA5 pull.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.evaluation import metrics as M
from meghdristi.evaluation.splits import SEASONS, TEST, TRAIN, VAL, check_periods, period_mask, season_of
from meghdristi.models import baselines as B
from meghdristi.models import mos_ml as ML
from meghdristi.models import nwp as N
from meghdristi.models.truth import Truth, load_truth

log = logging.getLogger(__name__)

LEADS = tuple(range(1, 8))
ML_LEADS = (1, 3, 5, 7)
STAT_MODELS = ("climatology", "persistence", "damped_persistence", "ridge")
NWP_MODELS = ("raw_ecmwf", "bias_corrected_ecmwf", "ridge_mos", "ridge_mos_blocked", "lgbm_mos", "lgbm_mos_blocked")
WINDOW = ("2024-08-01", "2025-07-31")  # MOS test months
REF = "climatology"
CI_STRATA = ("all", "below 1000 m")


@dataclass
class Scorecard:
    rows: pd.DataFrame
    dm: pd.DataFrame
    meta: dict = field(default_factory=dict)


def output_dir():
    path = data_dir("interim") / "baselines"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _strata(truth: Truth, cols: np.ndarray, dates: pd.DatetimeIndex) -> tuple[dict, dict]:
    """Column strata (type, mask over `cols`) and day strata (season -> boolean over dates)."""
    col_strata = {"all": ("overall", np.ones(len(cols), dtype=bool))}
    for name, m in truth.elevation_bands().items():
        col_strata[name] = ("elevation", m[cols])
    col_strata["below 1000 m"] = ("elevation", (truth.cells["elev_mean"].to_numpy() < 1000)[cols])
    col_strata["Northeast + West Bengal"] = ("region", truth.deep_dive_mask()[cols])
    seasons = season_of(dates)
    day_strata = {name: seasons == name for name in SEASONS}
    return col_strata, day_strata


def _row(base: dict, model: str, st: M.DayStats, ref: M.DayStats, ci: bool) -> dict:
    row = {**base, "model": model, "n_pairs": int(st.n.sum()), "mae": M.mae(st), "bias": M.bias(st), "acc": M.acc(st)}
    if ci:
        row["rmse"], row["rmse_lo"], row["rmse_hi"] = M.bootstrap_ci(M.rmse, st)
        if model == REF:
            row["msess_clim"], row["msess_lo"], row["msess_hi"] = 0.0, 0.0, 0.0
        else:
            row["msess_clim"], row["msess_lo"], row["msess_hi"] = M.bootstrap_ci(M.msess, st, ref)
    else:
        row["rmse"] = M.rmse(st)
        row["msess_clim"] = 0.0 if model == REF else M.msess(st, ref)
    return row


def score_block(
    preds: dict[str, np.ndarray],
    obs: np.ndarray,
    clim: np.ndarray,
    dates: pd.DatetimeIndex,
    truth: Truth,
    cols: np.ndarray,
    base: dict,
    rain: bool,
    dm_cols: np.ndarray | None = None,
) -> tuple[list[dict], dict[str, np.ndarray], np.ndarray]:
    """Score every model on the pairs where all of them (and the truth) are finite.

    Returns the result rows, the per-day squared-error means used by the DM test, and the common mask.
    """
    valid = np.isfinite(obs) & np.isfinite(clim)
    for p in preds.values():
        valid &= np.isfinite(p)
    col_strata, day_strata = _strata(truth, cols, dates)
    rows: list[dict] = []
    for name, (kind, cmask) in col_strata.items():
        if not cmask.any():
            continue
        stats = {m: M.day_stats(p[:, cmask], obs[:, cmask], clim[:, cmask], valid[:, cmask]) for m, p in preds.items()}
        rows += [_row({**base, "stratum_type": kind, "stratum": name}, m, s, stats[REF], ci=name in CI_STRATA)
                 for m, s in stats.items()]  # fmt: skip
        if kind == "overall":
            for sname, dmask in day_strata.items():
                idx = np.flatnonzero(dmask)
                if len(idx) == 0:
                    continue
                sub = {m: s.take(idx) for m, s in stats.items()}
                rows += [_row({**base, "stratum_type": "season", "stratum": sname}, m, s, sub[REF], ci=False)
                         for m, s in sub.items()]  # fmt: skip
            if rain:
                overall = {r["model"]: r for r in rows if r["stratum_type"] == "overall"}
                for thr in M.RAIN_THRESHOLDS_MM:
                    for m, p in preds.items():
                        c = M.categorical_stats(p, obs, thr, valid)
                        overall[m][f"csi_{thr}"], overall[m][f"freq_bias_{thr}"] = M.csi(c), M.frequency_bias(c)
    # Tests use the points where the truth is comparable with the model: for temperature, below 1000 m only.
    dm_valid = valid if dm_cols is None else valid & dm_cols[None, :]
    all_stats = {m: M.day_stats(p, obs, clim, dm_valid) for m, p in preds.items()}
    daily = {m: s.sq_err / np.maximum(s.n, 1) for m, s in all_stats.items()}
    n_per_day = next(iter(all_stats.values())).n
    daily = {m: np.where(n_per_day > 0, d, np.nan) for m, d in daily.items()}
    return rows, daily, valid


def _dm_rows(daily: dict[str, np.ndarray], base: dict, lead: int, rows: list[dict], dm_label: str) -> list[dict]:
    """Pairs worth testing: raw ECMWF vs climatology and vs the best statistical baseline, then the post-processing."""
    overall = {r["model"]: r["rmse"] for r in rows if r["stratum"] == dm_label and r["domain"] == base["domain"]}
    best_stat = min((m for m in STAT_MODELS if m in overall), key=lambda m: overall[m])
    pairs = [
        ("raw_ecmwf", REF, REF),
        ("raw_ecmwf", "best_statistical", best_stat),
        ("bias_corrected_ecmwf", "best_statistical", best_stat),
        ("bias_corrected_ecmwf", "raw_ecmwf", "raw_ecmwf"),
        ("ridge_mos", "bias_corrected_ecmwf", "bias_corrected_ecmwf"),
        ("ridge_mos", "best_statistical", best_stat),
        ("lgbm_mos", "ridge_mos", "ridge_mos"),
        ("lgbm_mos", "bias_corrected_ecmwf", "bias_corrected_ecmwf"),
        ("ridge_mos_blocked", "raw_ecmwf", "raw_ecmwf"),
        ("lgbm_mos_blocked", "raw_ecmwf", "raw_ecmwf"),
        ("lgbm_mos_blocked", "ridge_mos_blocked", "ridge_mos_blocked"),
    ]
    out = []
    for a, b_label, b in pairs:
        if a in daily and b in daily:
            stat, p = M.diebold_mariano(daily[a], daily[b], horizon=lead)
            out.append(
                {**base, "points": dm_label, "model_a": a, "model_b": b_label, "model_b_actual": b,
                 "dm_stat": stat, "p_value": p, "better": a if stat < 0 else b}
            )  # fmt: skip
    return out


def run_scorecard(
    leads: tuple[int, ...] = LEADS,
    variables: tuple[str, ...] = ("rain", "tmax", "tmin"),
    with_nwp: bool = True,
    ml_leads: tuple[int, ...] = ML_LEADS,
) -> Scorecard:
    check_periods()
    truth = load_truth(variables=variables)
    dates = truth.dates
    train_idx = np.flatnonzero(period_mask(dates, TRAIN))
    val_idx = np.flatnonzero(period_mask(dates, VAL))
    test_idx = np.flatnonzero(period_mask(dates, TEST))
    dates_test = dates[test_idx]
    all_cols = np.arange(len(truth.cells))
    nwp = N.load_nwp(truth.cells, ML.NWP_VARIABLES).upto(dates[-1]) if with_nwp else None

    rows: list[dict] = []
    dm_rows: list[dict] = []
    meta: dict = {
        "harmonics": {}, "ridge_lambda": {}, "ridge_val_mse": {}, "test_days": len(test_idx), "lgbm_importance": {},
    }  # fmt: skip
    for var in variables:
        rain = var == "rain"
        obs = truth.data[var]
        k = B.choose_harmonics(obs, dates, var)
        meta["harmonics"][var] = k
        clim = B.Climatology(k, non_negative=rain).fit(obs[train_idx], dates[train_idx])
        clim_all = clim.predict(dates)
        anom = (obs - clim_all).astype(np.float32)
        z = (anom / clim.sigma[None, :]).astype(np.float32)
        z7 = B.rolling_mean_7(z)
        log.info("%s: climatology with %d harmonics", var, k)

        window = (dates_test >= pd.Timestamp(WINDOW[0])) & (dates_test <= pd.Timestamp(WINDOW[1]))
        for lead in leads:
            ridge = B.RidgeAnomalyModel(lead).fit(z, z7, dates, train_idx, val_idx)
            meta["ridge_lambda"][f"{var}/{lead}"] = ridge.lam
            meta["ridge_val_mse"][f"{var}/{lead}"] = ridge.val_mse
            phi = B.fit_damping(anom, train_idx, lead)
            stat = {
                "climatology": clim_all[test_idx],
                "persistence": B.persistence(obs, test_idx, lead),
                "damped_persistence": B.damped_persistence(clim_all, anom, phi, test_idx, lead, rain),
                "ridge": ridge.predict(z, z7, clim.sigma, clim_all, dates, test_idx, rain),
            }
            base = {"variable": var, "lead": lead, "domain": "all land cells, 2022-2025"}
            block, _, _ = score_block(stat, obs[test_idx], clim_all[test_idx], dates_test, truth, all_cols, base, rain)
            rows += block
            log.info("%s lead %d: part A done", var, lead)

            if nwp is None:
                continue
            cids = nwp.cell_ids
            wdates = dates_test[window]
            obs_w = obs[test_idx][window][:, cids]
            clim_w = clim_all[test_idx][window][:, cids]
            preds_w = {m: p[window][:, cids] for m, p in stat.items()}
            # NWP calendar: positions of the NWP days inside the truth calendar
            pos = dates.get_indexer(nwp.dates)
            src = B.source_index(pos, lead)
            z_src = np.where((src >= 0)[:, None], z[np.maximum(src, 0)][:, cids], np.nan)
            sig = clim.sigma[cids][None, :]
            mos = N.ridge_mos(
                nwp.dates, obs[pos][:, cids], nwp.values[(var, lead)], clim_all[pos][:, cids],
                np.broadcast_to(sig, (len(pos), len(cids))), z_src, nwp.elevation_m, lead,
                WINDOW[0][:7], WINDOW[1][:7], rain,
            )  # fmt: skip
            bc = N.bias_corrected(
                nwp.dates, obs[pos][:, cids], nwp.values[(var, lead)], lead, WINDOW[0][:7], WINDOW[1][:7], rain
            )
            win_pos = nwp.dates.get_indexer(wdates)
            raw = nwp.values[(var, lead)][win_pos]
            if rain:
                raw = np.maximum(raw, 0.0)
            preds_n = {**preds_w, "raw_ecmwf": raw, "bias_corrected_ecmwf": bc[win_pos], "ridge_mos": mos[win_pos]}
            if lead in ml_leads:
                table = ML.build_table(
                    var, lead, nwp, obs[pos][:, cids], clim_all[pos][:, cids], clim.sigma[cids], z_src,
                    truth.cells.iloc[cids].reset_index(drop=True),
                )  # fmt: skip
                ml, importance = ML.run_mos_cv(table, nwp.dates, lead, WINDOW[0][:7], WINDOW[1][:7], rain)
                preds_n["ridge_mos_blocked"] = ml["ridge_blocked"][win_pos]
                preds_n["lgbm_mos"] = ml["lgbm_time"][win_pos]
                preds_n["lgbm_mos_blocked"] = ml["lgbm_blocked"][win_pos]
                meta["lgbm_importance"][f"{var}/{lead}"] = importance
            base_n = {"variable": var, "lead": lead, "domain": f"{len(cids)} NWP locations, Aug 2024-Jul 2025"}
            dm_cols = None if rain else (truth.cells["elev_mean"].to_numpy()[cids] < 1000)
            block_n, daily, _ = score_block(preds_n, obs_w, clim_w, wdates, truth, cids, base_n, rain, dm_cols)
            rows += block_n
            dm_rows += _dm_rows(daily, base_n, lead, block_n, "all" if rain else "below 1000 m")
            log.info("%s lead %d: part B done", var, lead)

    meta["nwp_locations"] = int(len(nwp.cell_ids)) if nwp else 0
    return Scorecard(rows=pd.DataFrame(rows), dm=pd.DataFrame(dm_rows), meta=meta)
