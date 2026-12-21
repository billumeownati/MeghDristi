"""Where does the post-processing help, and what does it use? (RQ3 and RQ6 deliverables)

* **Stratified skill**: the LightGBM model as it runs in production (no observation input) evaluated at *unseen*
  locations, against raw ECMWF, bias-corrected ECMWF and climatology, split by elevation, region, season. Same pairs,
  months and leakage rules as `scorecard.py`; temperature below 1000 m only.
* **Where the skill gain sits**: the RMSE reduction against raw ECMWF at each of the ~100 locations (a map).
* **What the model uses**: LightGBM's exact tree contributions (`pred_contrib`, the same quantity as TreeSHAP) averaged
  as mean |contribution| per input group, and the mean correction it applies to the raw forecast by elevation band.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from meghdristi.models import mos_ml as ML
from meghdristi.models import nwp as N
from meghdristi.models.operational import FEATURES
from meghdristi.models.scorecard import WINDOW
from meghdristi.stats.trends import REGIONS, region_mask

log = logging.getLogger(__name__)

LEADS = (1, 3, 5, 7)
TARGETS = ("tmax", "tmin", "rain")
SEASONS = {"Dec-Feb": (12, 1, 2), "Mar-May": (3, 4, 5), "Jun-Sep (monsoon)": (6, 7, 8, 9), "Oct-Nov": (10, 11)}
ELEV_BANDS = (("below 200 m", 0, 200), ("200-500 m", 200, 500), ("500-1000 m", 500, 1000),
              ("1000-2000 m", 1000, 2000), ("2000 m and above", 2000, 1e9))  # fmt: skip
GROUPS = {
    "ECMWF forecast of the target": ["z_nwp"],
    "Other ECMWF variables": [f"ecmwf_{v}" for v in ML.NWP_VARIABLES],
    "Terrain": ["elev_mean", "elev_std", "slope_mean", "aspect_cos", "aspect_sin"],
    "Land cover": ["lc_tree", "lc_crop", "lc_built", "lc_water", "lc_bare"],
    "Season and local climate": ["clim", "sigma", "sin1", "cos1"],
}


def _mse(pred: np.ndarray, obs: np.ndarray, valid: np.ndarray) -> float:
    return float(np.mean((pred[valid] - obs[valid]) ** 2)) if valid.any() else float("nan")


def stratified_skill() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(strata table, per-location table) for every target and lead."""
    strata, per_loc = [], []
    for su in ML.iter_setups(LEADS, TARGETS, WINDOW):
        out, _ = ML.run_mos_cv(
            su.table,
            su.nwp.dates,
            su.lead,
            WINDOW[0][:7],
            WINDOW[1][:7],
            su.rain,
            drop=("z_src",),
            schemes=("blocked",),
        )
        pred = out["lgbm_blocked"]
        raw = su.nwp.values[(su.variable, su.lead)]
        bc = N.bias_corrected(su.nwp.dates, su.obs, raw, su.lead, WINDOW[0][:7], WINDOW[1][:7], su.rain)
        valid = np.isfinite(su.obs) & np.isfinite(su.clim) & np.isfinite(raw) & np.isfinite(pred) & np.isfinite(bc)
        valid &= su.window[:, None]
        if not su.rain:
            valid &= su.low
        months = np.asarray(su.nwp.dates.month)
        masks: list[tuple[str, str, np.ndarray]] = [("all", "all", valid)]
        for name, lo, hi in ELEV_BANDS:
            masks.append(("elevation", name, valid & ((su.elev >= lo) & (su.elev < hi))[None, :]))
        for name, box in REGIONS.items():
            masks.append(("region", name, valid & region_mask(su.lat, su.lon, box)[None, :]))
        for name, ms in SEASONS.items():
            masks.append(("season", name, valid & np.isin(months, ms)[:, None]))
        for kind, name, m in masks:
            n = int(m.sum())
            if n < 300:
                continue
            mse = {k: _mse(v, su.obs, m) for k, v in
                   (("clim", su.clim), ("raw", raw), ("bc", bc), ("ml", pred))}  # fmt: skip
            strata.append(
                {"variable": su.variable, "lead": su.lead, "kind": kind, "stratum": name, "n_pairs": n,
                 "locations": int(m.any(axis=0).sum()),
                 "rmse_raw": mse["raw"] ** 0.5, "rmse_bc": mse["bc"] ** 0.5, "rmse_ml": mse["ml"] ** 0.5,
                 "skill_raw": 1 - mse["raw"] / mse["clim"], "skill_bc": 1 - mse["bc"] / mse["clim"],
                 "skill_ml": 1 - mse["ml"] / mse["clim"],
                 "rmse_cut_vs_raw": 1 - (mse["ml"] / mse["raw"]) ** 0.5}
            )  # fmt: skip
        for j in range(su.obs.shape[1]):
            col = valid[:, j]
            if col.sum() < 60:
                continue
            e_raw = np.mean((raw[col, j] - su.obs[col, j]) ** 2)
            e_ml = np.mean((pred[col, j] - su.obs[col, j]) ** 2)
            per_loc.append(
                {
                    "variable": su.variable, "lead": su.lead, "lat": su.lat[j], "lon": su.lon[j], "elev": su.elev[j],
                    "n": int(col.sum()), "rmse_cut_vs_raw": 1 - (e_ml / e_raw) ** 0.5,
                }
            )  # fmt: skip
        log.info("%s lead %d done", su.variable, su.lead)
    return pd.DataFrame(strata), pd.DataFrame(per_loc)


def contributions() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(share of mean |contribution| per input group, mean correction by elevation band), operational feature set."""
    import lightgbm as lgb

    groups, corr = [], []
    rng = np.random.default_rng(0)
    for su in ML.iter_setups(LEADS, TARGETS, WINDOW):
        t = su.table
        x = t.features[FEATURES]
        ok = np.isfinite(t.z_obs) & np.isfinite(x["z_nwp"].to_numpy())
        rows = np.flatnonzero(ok)
        booster = lgb.train(
            ML.LGBM_PARAMS, lgb.Dataset(x.iloc[rows], label=t.z_obs[rows]), num_boost_round=ML.LGBM_ROUNDS
        )
        sample = rng.choice(rows, min(20000, len(rows)), replace=False)
        contrib = booster.predict(x.iloc[sample], pred_contrib=True)[:, :-1]  # last column is the base value
        mean_abs = pd.Series(np.abs(contrib).mean(axis=0), index=FEATURES)
        total = mean_abs.sum()
        for g, cols in GROUPS.items():
            groups.append(
                {"variable": su.variable, "lead": su.lead, "group": g, "share": float(mean_abs[cols].sum() / total)}
            )
        # what the model changes: model - raw, in physical units, by elevation band of the location
        z_hat = booster.predict(x.iloc[sample])
        delta = z_hat * t.sigma[sample] + t.clim[sample] - t.features["ecmwf_" + su.variable].to_numpy()[sample]
        elev = t.features["elev_mean"].to_numpy()[sample]
        for name, lo, hi in ELEV_BANDS:
            m = (elev >= lo) & (elev < hi) & np.isfinite(delta)
            if m.sum() > 200 and (su.rain or hi <= 1000):
                corr.append(
                    {"variable": su.variable, "lead": su.lead, "band": name,
                     "mean_change": float(delta[m].mean()), "n": int(m.sum())}
                )  # fmt: skip
        log.info("%s lead %d contributions done", su.variable, su.lead)
    return pd.DataFrame(groups), pd.DataFrame(corr)
