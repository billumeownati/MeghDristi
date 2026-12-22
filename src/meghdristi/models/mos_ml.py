"""Gradient-boosted post-processing (LightGBM) of ECMWF forecasts, against a ridge on the same table.

For one target variable and lead the table has one row per (valid day, NWP location). The label is the standardised
anomaly of the IMD observation, (obs - climatology) / sigma, and the model output is turned back into
climatology + sigma * prediction. Features known at issue time:

* the raw ECMWF forecast of the target (as value and as standardised anomaly), and ECMWF rh, wind, pressure, tmax,
  tmin and rain at the same lead (the archive provides all six);
* the climatology of the target, the newest observed anomaly, and annual harmonics of the valid day;
* static terrain and land cover of the cell (elevation, relief, slope, aspect, tree, crop, built, water, bare).

Two evaluation schemes, both with the embargo of `evaluation.splits`:

* **time**: rolling origin by month, the same locations in train and test (what a pipeline refitted daily on its own
  stations would do);
* **blocked**: rolling origin by month, and the test location's whole spatial block (10 x 10 degrees) is left out of
  training, so the model forecasts places it has never seen (what the website needs for the ~5,000 cells that have no
  NWP history). Per-location bias correction is impossible there, which is the point of the terrain features.

No hyperparameter search: the NWP window has no spare period to tune on, so settings are fixed in advance.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.evaluation.splits import EMBARGO_DAYS, rolling_origin_months
from meghdristi.models import nwp as N
from meghdristi.models.baselines import TWO_PI, solve_ridge
from meghdristi.models.nwp import MOS_LAMBDA, NwpData

log = logging.getLogger(__name__)

BLOCK_DEG = 10.0
MIN_TRAIN_ROWS = 1500
NWP_VARIABLES = ("tmax", "tmin", "rain", "rh", "wind", "mslp")
STATIC = (
    "elev_mean",
    "elev_std",
    "slope_mean",
    "aspect_cos",
    "aspect_sin",
    "lc_tree",
    "lc_crop",
    "lc_built",
    "lc_water",
    "lc_bare",
)
LGBM_ROUNDS = 150
LGBM_PARAMS = {
    "objective": "regression",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_data_in_leaf": 50,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "feature_fraction": 0.8,
    "lambda_l2": 10.0,
    "seed": 0,
    "num_threads": 8,
    "verbosity": -1,
}


@dataclass
class MosTable:
    """Flattened (day, location) table with everything a post-processing model may use."""

    features: pd.DataFrame  # columns: see FEATURES
    z_obs: np.ndarray  # label, (rows,)
    clim: np.ndarray
    sigma: np.ndarray
    day: np.ndarray  # index into the NWP calendar, (rows,)
    loc: np.ndarray  # index into the NWP locations, (rows,)
    block: np.ndarray  # spatial block id of the location, (rows,)
    shape: tuple[int, int]  # (days, locations)
    importances: dict[str, float] = field(default_factory=dict)


def location_blocks(lat: np.ndarray, lon: np.ndarray, size: float = BLOCK_DEG) -> np.ndarray:
    """Integer block id of each point on a `size`-degree lattice."""
    iy = np.floor((lat - 5.0) / size).astype(int)
    ix = np.floor((lon - 65.0) / size).astype(int)
    return iy * 100 + ix


def build_table(
    variable: str,
    lead: int,
    nwp: NwpData,
    obs_n: np.ndarray,
    clim_n: np.ndarray,
    sigma_loc: np.ndarray,
    z_src: np.ndarray,
    cells: pd.DataFrame,
) -> MosTable:
    """All arrays except `cells` live on the NWP calendar: (days, locations). `cells` rows follow nwp.cell_ids."""
    n_days, n_loc = obs_n.shape
    raw = {v: nwp.values[(v, lead)] for v in NWP_VARIABLES}
    sigma = np.broadcast_to(sigma_loc[None, :], obs_n.shape)
    with np.errstate(invalid="ignore"):
        z_obs = (obs_n - clim_n) / sigma
        z_nwp = (raw[variable] - clim_n) / sigma
    phase = TWO_PI * (np.asarray(nwp.dates.dayofyear, dtype=float) - 1.0) / 365.25
    cols: dict[str, np.ndarray] = {
        "z_nwp": z_nwp,
        "z_src": z_src,
        "clim": clim_n,
        "sigma": sigma,
        "sin1": np.broadcast_to(np.sin(phase)[:, None], obs_n.shape),
        "cos1": np.broadcast_to(np.cos(phase)[:, None], obs_n.shape),
    }
    for v in NWP_VARIABLES:
        cols[f"ecmwf_{v}"] = raw[v]
    static = pd.read_parquet(data_dir("interim") / "static_features.parquet").set_index("cell_id")
    for name in STATIC:
        cols[name] = np.broadcast_to(static[name].reindex(cells["cell_id"]).to_numpy()[None, :], obs_n.shape)
    flat = {k: np.asarray(v, dtype=np.float32).reshape(-1) for k, v in cols.items()}
    day = np.repeat(np.arange(n_days), n_loc)
    loc = np.tile(np.arange(n_loc), n_days)
    blocks = location_blocks(cells["lat"].to_numpy(), cells["lon"].to_numpy())
    return MosTable(
        features=pd.DataFrame(flat),
        z_obs=np.asarray(z_obs, dtype=np.float32).reshape(-1),
        clim=np.asarray(clim_n, dtype=np.float32).reshape(-1),
        sigma=np.asarray(sigma, dtype=np.float32).reshape(-1),
        day=day,
        loc=loc,
        block=blocks[loc],
        shape=(n_days, n_loc),
    )


def _ridge_design(f: pd.DataFrame) -> np.ndarray:
    elev_z = ((f["elev_mean"] - 400.0) / 600.0).to_numpy(dtype=np.float64)
    zn = f["z_nwp"].to_numpy(dtype=np.float64)
    c, s = f["cos1"].to_numpy(dtype=np.float64), f["sin1"].to_numpy(dtype=np.float64)
    return np.column_stack([np.ones(len(f)), zn, zn * c, zn * s, zn * elev_z, f["z_src"], c, s])


def _fit_predict_ridge(train: pd.DataFrame, y: np.ndarray, test: pd.DataFrame) -> np.ndarray:
    x = _ridge_design(train)
    w = solve_ridge(x.T @ x, x.T @ y, MOS_LAMBDA, len(y))
    return _ridge_design(test) @ w


class _Boosted:
    """LightGBM regressor that remembers the average gain importance of the models it fitted."""

    def __init__(self) -> None:
        self.gain: dict[str, float] = {}
        self.fits = 0

    def fit_predict(self, train: pd.DataFrame, y: np.ndarray, test: pd.DataFrame) -> np.ndarray:
        import lightgbm as lgb

        booster = lgb.train(LGBM_PARAMS, lgb.Dataset(train, label=y), num_boost_round=LGBM_ROUNDS)
        imp = booster.feature_importance(importance_type="gain")
        total = float(imp.sum()) or 1.0
        for name, g in zip(train.columns, imp, strict=True):
            self.gain[name] = self.gain.get(name, 0.0) + float(g) / total
        self.fits += 1
        return booster.predict(test)

    def mean_importance(self) -> dict[str, float]:
        return {k: v / max(self.fits, 1) for k, v in self.gain.items()}


def run_mos_cv(
    table: MosTable,
    dates: pd.DatetimeIndex,
    lead: int,
    first_test_month: str,
    last_test_month: str,
    non_negative: bool,
    drop: tuple[str, ...] = (),
    schemes: tuple[str, ...] = ("time", "blocked"),
) -> tuple[dict[str, np.ndarray], dict[str, float]]:
    """Predictions (days, locations) of ridge and LightGBM under time and blocked CV, plus mean LightGBM importance.

    `drop` removes feature columns from LightGBM only (for ablations); `schemes` limits which CV schemes are run.
    """
    n_days, n_loc = table.shape
    out = {k: np.full((n_days, n_loc), np.nan, dtype=np.float32) for k in
           ("ridge_time", "lgbm_time", "ridge_blocked", "lgbm_blocked")}  # fmt: skip
    ok_row = np.isfinite(table.z_obs) & np.isfinite(table.features[["z_nwp", "z_src"]]).all(axis=1).to_numpy()
    feats = table.features
    lg = feats.drop(columns=list(drop))
    boosted = _Boosted()

    def store(key: str, rows: np.ndarray, zhat: np.ndarray) -> None:
        pred = table.clim[rows] + zhat * table.sigma[rows]
        pred = np.maximum(pred, 0.0) if non_negative else pred
        out[key][table.day[rows], table.loc[rows]] = pred

    for _month, train_days, test_days in rolling_origin_months(
        dates, first_test_month, last_test_month, lead, EMBARGO_DAYS
    ):
        train_row = train_days[table.day] & ok_row
        test_row = (
            test_days[table.day] & np.isfinite(feats["z_nwp"].to_numpy()) & np.isfinite(feats["z_src"].to_numpy())
        )
        if train_row.sum() < MIN_TRAIN_ROWS or not test_row.any():
            continue
        tr_idx, te_idx = np.flatnonzero(train_row), np.flatnonzero(test_row)
        if "time" in schemes:
            store("ridge_time", te_idx, _fit_predict_ridge(feats.iloc[tr_idx], table.z_obs[tr_idx], feats.iloc[te_idx]))
            store("lgbm_time", te_idx, boosted.fit_predict(lg.iloc[tr_idx], table.z_obs[tr_idx], lg.iloc[te_idx]))
        for b in np.unique(table.block[te_idx]) if "blocked" in schemes else []:
            te_b = te_idx[table.block[te_idx] == b]
            tr_b = tr_idx[table.block[tr_idx] != b]
            if len(tr_b) < MIN_TRAIN_ROWS:
                continue
            store("ridge_blocked", te_b, _fit_predict_ridge(feats.iloc[tr_b], table.z_obs[tr_b], feats.iloc[te_b]))
            store("lgbm_blocked", te_b, boosted.fit_predict(lg.iloc[tr_b], table.z_obs[tr_b], lg.iloc[te_b]))
    return out, boosted.mean_importance()


@dataclass
class Setup:
    """Everything a post-processing experiment needs for one (variable, lead), all on the NWP calendar."""

    variable: str
    lead: int
    rain: bool
    table: MosTable
    nwp: NwpData
    obs: np.ndarray  # (days, locations)
    clim: np.ndarray
    window: np.ndarray  # (days,) True inside the scored period
    low: np.ndarray  # (1, locations) True below 1000 m
    lat: np.ndarray  # (locations,)
    lon: np.ndarray  # (locations,)
    elev: np.ndarray  # (locations,) mean elevation of the cell, m


def iter_setups(leads: tuple[int, ...], variables: tuple[str, ...], window: tuple[str, str], truth=None):
    """Yield a `Setup` per (variable, lead): the shared preparation of the scorecard, the ablation and the quantiles.

    `truth` replaces the observations read from the cube (retraining adds months the cube does not have yet).
    """
    from meghdristi.evaluation.splits import TRAIN, check_periods, period_mask
    from meghdristi.models import baselines as B
    from meghdristi.models.truth import load_truth

    check_periods()
    if truth is None:
        truth = load_truth(variables=variables)
    dates = truth.dates
    train_idx = np.flatnonzero(period_mask(dates, TRAIN))
    nwp = N.load_nwp(truth.cells, NWP_VARIABLES).upto(dates[-1])
    cids = nwp.cell_ids
    pos = dates.get_indexer(nwp.dates)
    cells = truth.cells.iloc[cids].reset_index(drop=True)
    in_window = np.asarray((nwp.dates >= pd.Timestamp(window[0])) & (nwp.dates <= pd.Timestamp(window[1])))
    low = (cells["elev_mean"].to_numpy() < 1000)[None, :]
    for var in variables:
        rain = var == "rain"
        obs = truth.data[var]
        k = B.choose_harmonics(obs, dates, var)
        clim = B.Climatology(k, non_negative=rain).fit(obs[train_idx], dates[train_idx])
        clim_all = clim.predict(dates)
        z = ((obs - clim_all) / clim.sigma[None, :]).astype(np.float32)
        for lead in leads:
            src = B.source_index(pos, lead)
            z_src = np.where((src >= 0)[:, None], z[np.maximum(src, 0)][:, cids], np.nan)
            obs_n, clim_n = obs[pos][:, cids], clim_all[pos][:, cids]
            table = build_table(var, lead, nwp, obs_n, clim_n, clim.sigma[cids], z_src, cells)
            yield Setup(
                var, lead, rain, table, nwp, obs_n, clim_n, in_window, low,
                cells["lat"].to_numpy(), cells["lon"].to_numpy(), cells["elev_mean"].to_numpy(),
            )  # fmt: skip
