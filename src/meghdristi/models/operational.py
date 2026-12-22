"""The models that run every day: training, saving and applying them.

Differences from the research experiments in `mos_ml` and `quantiles`, all forced by what exists at issue time:

* **No observation input.** The newest IMD grid arrives days late, so `z_src` is dropped (the ablation in
  `reports/baselines.md` shows what that costs: 0.09 of Tmax skill at day 1, 0.01 at day 7).
* **One model for every cell.** Trained on the ~100 NWP locations, applied to all grid cells; the unseen-location
  results in `reports/quantiles.md` are the honest estimate of how that works.
* **Temperature only below 1,000 m**: the observations used for training are unreliable above that.
* **Quantiles P10, P50, P90** per variable and lead (tmax, tmin, rain). Temperature bands are widened by a conformal
  shift measured on the newest 90 days, rain is left uncalibrated (see `reports/quantiles_notes.md`).

Everything the daily job needs is written to `models/operational/` (small enough to commit): `meta.json`,
`climatology.npz`, `cell_static.npz` and `boosters.json.gz`.
"""

from __future__ import annotations

import gzip
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import data_dir, project_root
from meghdristi.evaluation.splits import EMBARGO_DAYS, TRAIN, period_mask
from meghdristi.models import baselines as B
from meghdristi.models import mos_ml as ML
from meghdristi.models.quantiles import CAL_DAYS, QUANTILE_ROUNDS, _quantile_params, conformal_shift
from meghdristi.models.scorecard import WINDOW

log = logging.getLogger(__name__)

TARGETS = ("tmax", "tmin", "rain")
# The last day the committed models learned from. Later months are what `models verify-recent` tests them on, so
# moving it is a deliberate step (models/retrain.py), not something a newer download should do by itself.
LAST_TRAIN_DAY = "2025-07-31"
LEADS = tuple(range(1, 8))
OP_TAUS = (0.1, 0.5, 0.9)
PRODUCT = {0.1: "ml_p10", 0.5: "ml_p50", 0.9: "ml_p90"}
CALIBRATED = ("tmax", "tmin")
FEATURES = [
    "z_nwp", "clim", "sigma", "sin1", "cos1",
    *[f"ecmwf_{v}" for v in ML.NWP_VARIABLES],
    *ML.STATIC,
]  # fmt: skip
MODEL_VERSION = "lgbm-q-v2"  # v2: rain is shown as the expected amount, not the median
RAIN_AMOUNT_FILE = "rain_amount.json.gz"
# IMD's 1-degree temperature record is unreliable in the mountains (reports/baselines_notes.md), so the models learned
# something that is not the real temperature there (at Leh, 4,500 m: raw ECMWF -12 C, model +12 C in December).
# No MeghDristi temperature is produced for cells at or above this mean elevation; raw ECMWF is still shown.
TEMP_MAX_ELEVATION_M = 1000.0


def op_dir() -> Path:
    return project_root() / "models" / "operational"


def _fit_quantiles(x: pd.DataFrame, y: np.ndarray) -> dict[float, object]:
    import lightgbm as lgb

    data = lgb.Dataset(x, label=y)
    return {t: lgb.train(_quantile_params(t), data, num_boost_round=QUANTILE_ROUNDS) for t in OP_TAUS}


def _predict(models: dict[float, object], x: pd.DataFrame) -> np.ndarray:
    return np.sort(np.stack([models[t].predict(x) for t in OP_TAUS]), axis=0)  # (3, rows), no crossing


def fit_setup(su: ML.Setup, use_day: np.ndarray | None = None) -> tuple[dict[float, object], np.ndarray, int]:
    """The quantile models and conformal shift (standardised units) for one variable and lead, plus the rows used.

    `use_day` limits training to some days of the NWP calendar (the risk backtest holds the others out).
    """
    t = su.table
    x = t.features[FEATURES]
    ok = np.isfinite(t.z_obs) & np.isfinite(x["z_nwp"].to_numpy())
    if use_day is not None:
        ok &= use_day[t.day]
    day_ids = np.unique(t.day[ok])
    shift = np.zeros(len(OP_TAUS))
    if su.variable in CALIBRATED:
        cal_days = np.isin(t.day, day_ids[-CAL_DAYS:])
        fit_days = np.isin(t.day, day_ids[: max(len(day_ids) - CAL_DAYS - su.lead - EMBARGO_DAYS, 0)])
        fit, cal = np.flatnonzero(ok & fit_days), np.flatnonzero(ok & cal_days)
        q_cal = _predict(_fit_quantiles(x.iloc[fit], t.z_obs[fit]), x.iloc[cal])
        five = np.stack([q_cal[0], q_cal[0], q_cal[1], q_cal[2], q_cal[2]])  # P10 P10 P50 P90 P90 for the 80% band
        s5 = conformal_shift(five, t.z_obs[cal])
        shift = np.array([s5[0], s5[2], s5[4]])  # P10, P50 (=0), P90 from the central 80% interval
    rows = np.flatnonzero(ok)
    return _fit_quantiles(x.iloc[rows], t.z_obs[rows]), shift, int(len(rows))


def train_operational(out: Path | None = None, last_day: str = LAST_TRAIN_DAY, truth=None) -> Path:
    """Fit climatologies and all quantile models on the NWP days up to `last_day` and write the bundle."""
    from meghdristi.models.truth import load_truth

    out = out or op_dir()
    out.mkdir(parents=True, exist_ok=True)
    if truth is None:
        truth = load_truth(variables=TARGETS)
    dates = truth.dates
    train_idx = np.flatnonzero(period_mask(dates, TRAIN))
    arrays: dict[str, np.ndarray] = {}
    harmonics: dict[str, int] = {}
    for var in TARGETS:
        k = B.choose_harmonics(truth.data[var], dates, var)
        clim = B.Climatology(k, non_negative=var == "rain").fit(truth.data[var][train_idx], dates[train_idx])
        harmonics[var] = k
        arrays[f"beta_{var}"] = clim.beta.astype(np.float32)
        arrays[f"sigma_{var}"] = clim.sigma.astype(np.float32)
    np.savez_compressed(out / "climatology.npz", **arrays)

    static = pd.read_parquet(data_dir("interim") / "static_features.parquet").set_index("cell_id")
    n_cells = len(truth.cells)
    cell_static = static[list(ML.STATIC)].reindex(np.arange(n_cells)).to_numpy(dtype=np.float32)
    np.savez_compressed(out / "cell_static.npz", static=cell_static, lat=truth.cells["lat"], lon=truth.cells["lon"])

    boosters: dict[str, dict[str, dict[str, str]]] = {}
    shifts: dict[str, dict[str, list[float]]] = {}
    rows_used: dict[str, int] = {}
    used = None
    for su in ML.iter_setups(LEADS, TARGETS, WINDOW, truth=truth):
        used = np.asarray(su.nwp.dates <= pd.Timestamp(last_day))
        models, shift, n_rows = fit_setup(su, used)
        boosters.setdefault(su.variable, {})[str(su.lead)] = {
            str(tau): m.model_to_string() for tau, m in models.items()
        }
        shifts.setdefault(su.variable, {})[str(su.lead)] = [float(v) for v in shift]
        rows_used[f"{su.variable}/{su.lead}"] = n_rows
        log.info("%s lead %d: %d rows, shift %s", su.variable, su.lead, n_rows, np.round(shift, 3))

    with gzip.open(out / "boosters.json.gz", "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(boosters, f, separators=(",", ":"))
    meta = {
        "version": MODEL_VERSION,
        "features": FEATURES,
        "taus": list(OP_TAUS),
        "harmonics": harmonics,
        "conformal_shift_z": shifts,
        "trained_rows": rows_used,
        "nwp_months": [f"{su.nwp.dates[used][0]:%Y-%m}", f"{su.nwp.dates[used][-1]:%Y-%m}"],
        "n_cells": n_cells,
        "rounds": QUANTILE_ROUNDS,
        "lgbm_params": ML.LGBM_PARAMS,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

    from meghdristi.models import rain_amount  # it builds on this module

    rain_amount.train(last_day=last_day, out=out, truth=truth)  # the same days as the quantile models above
    return out


class OperationalModels:
    """Loads the bundle and turns raw ECMWF daily values at every cell into P10/P50/P90 forecasts."""

    def __init__(self, directory: Path | None = None) -> None:
        import lightgbm as lgb

        d = directory or op_dir()
        self.meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        clim = np.load(d / "climatology.npz")
        self.beta = {v: clim[f"beta_{v}"] for v in TARGETS}
        self.sigma = {v: clim[f"sigma_{v}"] for v in TARGETS}
        st = np.load(d / "cell_static.npz")
        self.static, self.lat, self.lon = st["static"], st["lat"], st["lon"]
        with gzip.open(d / "boosters.json.gz", "rt", encoding="utf-8") as f:
            raw = json.load(f)
        self.models = {
            v: {int(ld): {float(t): lgb.Booster(model_str=s) for t, s in taus.items()} for ld, taus in leads.items()}
            for v, leads in raw.items()
        }
        # Expected rainfall (rain_amount.py). Kept beside the quantile bundle so one can be rebuilt without the other.
        amount = d / RAIN_AMOUNT_FILE
        self.amount = {}
        if amount.exists():
            with gzip.open(amount, "rt", encoding="utf-8") as f:
                self.amount = {int(ld): lgb.Booster(model_str=s) for ld, s in json.load(f)["boosters"].items()}

    def climatology(self, var: str, date: pd.Timestamp) -> np.ndarray:
        design = B.harmonic_design(pd.DatetimeIndex([date]), self.meta["harmonics"][var])
        out = (design @ self.beta[var].T)[0]
        return np.maximum(out, 0.0) if var == "rain" else out

    def predict(self, var: str, lead: int, valid: pd.Timestamp, ecmwf: dict[str, np.ndarray]) -> np.ndarray:
        """(3, cells) P10/P50/P90 in physical units; NaN where a cell has no climatology or no ECMWF value.

        `ecmwf` maps each of the six variable names to a (cells,) array of that day's ECMWF value.
        """
        clim, sigma = self.climatology(var, valid), self.sigma[var]
        x = self.features(var, valid, ecmwf)
        z = _predict(self.models[var][lead], x)
        z = z + np.asarray(self.meta["conformal_shift_z"][var][str(lead)])[:, None]
        phys = clim[None, :] + z * sigma[None, :]
        phys = np.sort(phys, axis=0)
        if var == "rain":
            phys = np.maximum(phys, 0.0)
        bad = ~np.isfinite(clim) | ~np.isfinite(sigma) | ~np.isfinite(ecmwf[var])
        if var in ("tmax", "tmin"):
            bad |= ~(self.static[:, list(ML.STATIC).index("elev_mean")] < TEMP_MAX_ELEVATION_M)
        phys[:, bad] = np.nan
        return phys

    def predict_rain_amount(self, lead: int, valid: pd.Timestamp, ecmwf: dict[str, np.ndarray]) -> np.ndarray:
        """(cells,) expected rainfall in mm; NaN where a cell has no climatology or no ECMWF value."""
        clim, sigma = self.climatology("rain", valid), self.sigma["rain"]
        z = self.amount[lead].predict(self.features("rain", valid, ecmwf))
        out = np.maximum(clim + z * sigma, 0.0)
        out[~np.isfinite(clim) | ~np.isfinite(sigma) | ~np.isfinite(ecmwf["rain"])] = np.nan
        return out

    def features(self, var: str, valid: pd.Timestamp, ecmwf: dict[str, np.ndarray]) -> pd.DataFrame:
        """The model inputs for one valid day, a row per cell."""
        clim, sigma = self.climatology(var, valid), self.sigma[var]
        phase = 2 * np.pi * (valid.dayofyear - 1.0) / 365.25
        cols: dict[str, np.ndarray] = {
            "z_nwp": (ecmwf[var] - clim) / sigma,
            "clim": clim,
            "sigma": sigma,
            "sin1": np.full(len(clim), np.sin(phase)),
            "cos1": np.full(len(clim), np.cos(phase)),
        }
        for v in ML.NWP_VARIABLES:
            cols[f"ecmwf_{v}"] = ecmwf[v]
        for i, name in enumerate(ML.STATIC):
            cols[name] = self.static[:, i]
        return pd.DataFrame({k: np.asarray(v, dtype=np.float32) for k, v in cols.items()})[self.meta["features"]]
