"""Downscaling and bias correction over Northeast India and West Bengal (research question 4).

Two tasks on the fields fetched by ``data/gee_downscale.py`` (train 2001-2014, tune 2015-2016, test 2017-2019):

* **Temperature**: ERA5 0.25 degree to ERA5-Land 0.1 degree. ERA5-Land is itself a model run driven by ERA5, not an
  observation, so this measures how well a method reproduces that finer model, no more.
* **Rain**: ERA5 to the IMD 0.25 degree observations (bias correction: same grid, different source).

Each is scored twice on the test years: at places whose past the method has seen, and at places it has not (2 degree
blocks left out in turn), which is what matters where there is no fine history.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter

from meghdristi.config import data_dir
from meghdristi.data import gee_downscale as G
from meghdristi.data.cube import open_cube
from meghdristi.data.regrid import overlap_weights
from meghdristi.evaluation import metrics

log = logging.getLogger(__name__)

TRAIN = ("2001-01-01", "2014-12-31")
VAL = ("2015-01-01", "2016-12-31")
TEST = ("2017-01-01", "2019-12-31")
FOLDS = 4
BLOCK_DEG = 2.0
TRAIN_ROWS = 1_500_000
VAL_ROWS = 300_000
MAX_ROUNDS = 800
LAPSE_C_PER_M = 0.0065
THRESHOLDS_MM = metrics.RAIN_THRESHOLDS_MM
PARAMS = {
    "learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 200, "feature_fraction": 0.8, "lambda_l2": 5.0,
    "seed": 0, "verbosity": -1,
}  # fmt: skip


def cache_path(name: str) -> Path:
    """Where `models unet` leaves its test-year predictions for the report."""
    path = data_dir("interim") / "downscale"
    path.mkdir(parents=True, exist_ok=True)
    return path / f"unet_{name}.npz"


def period(dates: pd.DatetimeIndex, span: tuple[str, str]) -> np.ndarray:
    return np.asarray((dates >= span[0]) & (dates <= span[1]))


def bilinear(grid: G.Grid, lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each point: the four surrounding nodes of `grid` (flat indices) and their weights, each (points, 4)."""
    y = (grid.north - lat) / grid.step
    x = (lon - grid.west) / grid.step
    if y.min() < -1e-6 or x.min() < -1e-6 or y.max() > grid.height - 1 + 1e-6 or x.max() > grid.width - 1 + 1e-6:
        raise ValueError("a point lies outside the grid")
    y0 = np.clip(np.floor(y + 1e-6).astype(int), 0, grid.height - 2)
    x0 = np.clip(np.floor(x + 1e-6).astype(int), 0, grid.width - 2)
    fy, fx = np.clip(y - y0, 0, 1), np.clip(x - x0, 0, 1)
    index = np.stack([y0 * grid.width + x0, y0 * grid.width + x0 + 1,
                      (y0 + 1) * grid.width + x0, (y0 + 1) * grid.width + x0 + 1], axis=1)  # fmt: skip
    weight = np.stack([(1 - fy) * (1 - fx), (1 - fy) * fx, fy * (1 - fx), fy * fx], axis=1)
    return index, weight.astype(np.float32)


def blocks_to_folds(lat: np.ndarray, lon: np.ndarray, folds: int = FOLDS) -> np.ndarray:
    """A fold number per point: whole BLOCK_DEG squares, spread so that neighbouring blocks differ."""
    row = np.floor(lat / BLOCK_DEG).astype(int)
    col = np.floor(lon / BLOCK_DEG).astype(int)
    return (col + 2 * row) % folds


@dataclass
class Region:
    """Heights on both grids, shared by the two tasks."""

    dates: pd.DatetimeIndex
    coarse: dict[str, np.ndarray]  # name -> (days, coarse nodes)
    smooth: dict[str, np.ndarray]  # the same, averaged over each node's 3x3 neighbourhood
    coarse_elev: np.ndarray  # (coarse nodes,)
    elev_wide: dict[str, np.ndarray]


def load_region(years: range = G.YEARS) -> Region:
    dates = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31")
    coarse, smooth = {}, {}
    for name in ("coarse_tmax", "coarse_tmin", "coarse_rain"):
        cube = np.concatenate([np.load(G.raw_dir() / f"{name}_{y}.npz")["values"] for y in years])
        key = name.removeprefix("coarse_")
        coarse[key] = cube.reshape(len(dates), -1)
        smooth[key] = uniform_filter(cube, size=(1, 3, 3), mode="nearest").reshape(len(dates), -1)
    z = np.load(G.raw_dir() / "elevation.npz")
    wy = overlap_weights(z["lat"], 0.1, G.COARSE.lat, G.COARSE.step)
    wx = overlap_weights(z["lon"], 0.1, G.COARSE.lon, G.COARSE.step)
    coarse_elev = (wy @ z["mean"] @ wx.T).astype(np.float32).ravel()
    return Region(dates, coarse, smooth, coarse_elev, {k: z[k] for k in ("mean", "std", "lat", "lon")})


@dataclass
class Points:
    """Target points (fine pixels or IMD cells): where they are and how to reach the coarse grid from them."""

    lat: np.ndarray
    lon: np.ndarray
    elev: np.ndarray
    elev_std: np.ndarray
    coarse_elev: np.ndarray  # the height ERA5 "sees" there
    index: np.ndarray
    weight: np.ndarray

    def interp(self, field: np.ndarray, days: np.ndarray, points: np.ndarray) -> np.ndarray:
        """Bilinear value of a (days, coarse nodes) field for paired day and point indices."""
        out = np.zeros(len(days), dtype=np.float32)
        for k in range(4):
            out += self.weight[points, k] * field[days, self.index[points, k]]
        return out


def make_points(region: Region, lat: np.ndarray, lon: np.ndarray) -> Points:
    index, weight = bilinear(G.COARSE, lat, lon)
    wide = region.elev_wide
    step_i = np.rint((wide["lat"][0] - lat) / 0.1).astype(int)
    step_j = np.rint((lon - wide["lon"][0]) / 0.1).astype(int)
    coarse_elev = (region.coarse_elev[index] * weight).sum(axis=1)
    elev, spread = (wide[k][step_i, step_j].astype(np.float32) for k in ("mean", "std"))
    return Points(lat.astype(np.float32), lon.astype(np.float32), elev, spread, coarse_elev.astype(np.float32),
                  index, weight)  # fmt: skip


def features(region: Region, pts: Points, days: np.ndarray, points: np.ndarray) -> pd.DataFrame:
    """Model inputs for paired (day, point) indices. Nothing here uses the fine field or the observations."""
    phase = 2 * np.pi * (region.dates.dayofyear.to_numpy()[days] - 1) / 365.25
    value = {v: pts.interp(region.coarse[v], days, points) for v in ("tmax", "tmin", "rain")}
    around = {v: pts.interp(region.smooth[v], days, points) for v in ("tmax", "tmin", "rain")}
    cols = {
        "tmax": value["tmax"], "tmin": value["tmin"], "rain": value["rain"],
        "tmax_local": value["tmax"] - around["tmax"], "tmin_local": value["tmin"] - around["tmin"],
        "rain_around": around["rain"], "range": value["tmax"] - value["tmin"],
        "dz": pts.elev[points] - pts.coarse_elev[points], "elev": pts.elev[points], "elev_std": pts.elev_std[points],
        "coarse_elev": pts.coarse_elev[points], "lat": pts.lat[points], "lon": pts.lon[points],
        "sin1": np.sin(phase), "cos1": np.cos(phase),
    }  # fmt: skip
    return pd.DataFrame({k: np.asarray(v, dtype=np.float32) for k, v in cols.items()})


def sample_pairs(days: np.ndarray, points: np.ndarray, n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    return rng.choice(days, n), rng.choice(points, n)


def fit_lgbm(region: Region, pts: Points, target: np.ndarray, base: str | None, points: np.ndarray, objective: dict):
    """LightGBM on (target - interpolated `base`), or on the target itself. Early stopping on the tuning years."""
    import lightgbm as lgb

    def table(span: tuple[str, str], n: int, seed: int):
        days, where = sample_pairs(np.flatnonzero(period(region.dates, span)), points, n, seed)
        y = target[days, where]
        ok = np.isfinite(y)
        days, where, y = days[ok], where[ok], y[ok]
        if base is not None:
            y = y - pts.interp(region.coarse[base], days, where)
        return lgb.Dataset(features(region, pts, days, where), label=y, free_raw_data=False)

    train = table(TRAIN, TRAIN_ROWS, 1)
    val = table(VAL, VAL_ROWS, 2)
    return lgb.train({**PARAMS, **objective}, train, num_boost_round=MAX_ROUNDS, valid_sets=[val],
                     callbacks=[lgb.early_stopping(40, verbose=False)])  # fmt: skip


def predict_grid(booster, region: Region, pts: Points, days: np.ndarray, points: np.ndarray, base: str | None):
    """(len(days), len(points)) predictions, a month of days at a time."""
    out = np.empty((len(days), len(points)), dtype=np.float32)
    for start in range(0, len(days), 30):
        chunk = days[start : start + 30]
        d, p = np.repeat(chunk, len(points)), np.tile(points, len(chunk))
        pred = booster.predict(features(region, pts, d, p)).astype(np.float32)
        if base is not None:
            pred += pts.interp(region.coarse[base], d, p)
        out[start : start + 30] = pred.reshape(len(chunk), len(points))
    return out


def interpolated(region: Region, pts: Points, name: str, days: np.ndarray) -> np.ndarray:
    n = len(pts.lat)
    d, p = np.repeat(days, n), np.tile(np.arange(n), len(days))
    return pts.interp(region.coarse[name], d, p).reshape(len(days), n)


def month_offsets(residual: np.ndarray, months: np.ndarray) -> np.ndarray:
    """(12, points) mean residual by calendar month."""
    return np.stack([np.nanmean(residual[months == m], axis=0) for m in range(1, 13)])


def lapse_fit(residual: np.ndarray, months: np.ndarray, dz: np.ndarray) -> np.ndarray:
    """(12, 2) intercept and slope of the residual against the height difference, one line per calendar month."""
    out = np.zeros((12, 2))
    for m in range(1, 13):
        mean = np.nanmean(residual[months == m], axis=0)
        ok = np.isfinite(mean)
        slope, intercept = np.polyfit(dz[ok], mean[ok], 1)
        out[m - 1] = intercept, slope
    return out


# --- temperature ----------------------------------------------------------------------------------------------


@dataclass
class Temperature:
    pts: Points
    fine: np.ndarray  # (days, pixels) ERA5-Land
    mask: np.ndarray  # (81, 118) land
    test: np.ndarray
    preds: dict[str, dict[str, np.ndarray]]  # setting -> method -> (test days, pixels)
    rounds: dict[str, int]


def load_fine(name: str, years: range = G.YEARS) -> tuple[np.ndarray, np.ndarray]:
    """(days, land pixels) and the (81, 118) land mask."""
    first = np.load(G.raw_dir() / f"fine_{name}_{years[0]}.npz")["values"]
    mask = np.isfinite(first[0])
    parts = [first[:, mask]]
    parts += [np.load(G.raw_dir() / f"fine_{name}_{y}.npz")["values"][:, mask] for y in years[1:]]
    return np.concatenate(parts), mask


def run_temperature(region: Region, var: str) -> Temperature:
    fine, mask = load_fine(var)
    lat, lon = np.meshgrid(G.FINE.lat, G.FINE.lon, indexing="ij")
    pts = make_points(region, lat[mask], lon[mask])
    every = np.arange(len(pts.lat))
    months = region.dates.month.to_numpy()
    train = np.flatnonzero(period(region.dates, TRAIN))
    test = np.flatnonzero(period(region.dates, TEST))
    residual = fine[train] - interpolated(region, pts, var, train)
    base = interpolated(region, pts, var, test)
    dz = pts.elev - pts.coarse_elev
    folds = blocks_to_folds(pts.lat, pts.lon)

    seen = {"bilinear": base, "fixed lapse rate": base - LAPSE_C_PER_M * dz}
    unseen = dict(seen)
    line = lapse_fit(residual, months[train], dz)
    seen["fitted lapse rate"] = base + (line[months[test] - 1, 0][:, None] + line[months[test] - 1, 1][:, None] * dz)
    offsets = month_offsets(residual, months[train]).astype(np.float32)
    seen["monthly pixel offset"] = base + offsets[months[test] - 1]

    booster = fit_lgbm(region, pts, fine, var, every, {"objective": "regression"})
    seen["LightGBM"] = predict_grid(booster, region, pts, test, every, var)
    rounds = {"LightGBM": booster.best_iteration}
    log.info("%s: all-pixel model, %d rounds", var, booster.best_iteration)

    # Where there is history, the fair question is whether learning adds anything to the pixel's own offset.
    beyond = fit_lgbm(region, pts, fine - offsets[months - 1], var, every, {"objective": "regression"})
    seen["offset + LightGBM"] = predict_grid(beyond, region, pts, test, every, var) + offsets[months[test] - 1]
    rounds["offset + LightGBM"] = beyond.best_iteration
    log.info("%s: model on top of the offsets, %d rounds", var, beyond.best_iteration)

    unseen["fitted lapse rate"] = np.empty_like(base)
    unseen["LightGBM"] = np.empty_like(base)
    for k in range(FOLDS):
        held, rest = every[folds == k], every[folds != k]
        line = lapse_fit(residual[:, rest], months[train], dz[rest])
        unseen["fitted lapse rate"][:, held] = base[:, held] + (
            line[months[test] - 1, 0][:, None] + line[months[test] - 1, 1][:, None] * dz[held]
        )
        model = fit_lgbm(region, pts, fine, var, rest, {"objective": "regression"})
        unseen["LightGBM"][:, held] = predict_grid(model, region, pts, test, held, var)
        log.info("%s: fold %d of %d done", var, k + 1, FOLDS)
    return Temperature(pts, fine, mask, test, {"seen": seen, "unseen": unseen}, rounds)


# --- rain ------------------------------------------------------------------------------------------------------


@dataclass
class Rain:
    pts: Points
    obs: np.ndarray  # (days, cells) IMD, mm
    test: np.ndarray
    preds: dict[str, dict[str, np.ndarray]]
    objective: str


def load_imd_rain(dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(days, cells) observed rain over the box's Indian land cells, with their latitude and longitude."""
    cube = open_cube("imd")
    lat = cube["lat"].values[(cube["lat"].values >= G.FINE.lat.min()) & (cube["lat"].values <= G.FINE.lat.max())]
    lon = cube["lon"].values[(cube["lon"].values >= G.FINE.lon.min()) & (cube["lon"].values <= G.FINE.lon.max())]
    land = cube["cell_id"].sel(lat=lat, lon=lon).values >= 0
    obs = cube["rain"].sel(lat=lat, lon=lon, time=dates).values[:, land].astype(np.float32)
    grid_lat, grid_lon = np.meshgrid(lat, lon, indexing="ij")
    return obs, grid_lat[land], grid_lon[land]


def rain_region(region: Region) -> Region:
    """IMD's day D ends at 08:30 IST (03:00 UTC), so it is mostly the UTC day before: shift ERA5 forward by one day."""
    def shift(fields: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        return {k: np.concatenate([v[:1], v[:-1]]) for k, v in fields.items()}

    return Region(region.dates, shift(region.coarse), shift(region.smooth), region.coarse_elev, region.elev_wide)


def quantile_map(train_model: np.ndarray, train_obs: np.ndarray, x: np.ndarray, q: int = 100) -> np.ndarray:
    """Map each value of `x` from the model's distribution to the observed one (empirical quantiles)."""
    levels = np.linspace(0, 1, q + 1)
    src = np.quantile(train_model, levels)
    dst = np.quantile(train_obs[np.isfinite(train_obs)], levels)
    src, first = np.unique(src, return_index=True)  # many zeros: keep the first of each repeated value
    out = np.interp(x, src, dst[first])
    above = x > src[-1]
    out[above] = np.maximum(x[above] + dst[-1] - src[-1], 0.0)  # beyond the training range: keep the last difference
    return out


def map_months(train_months: np.ndarray, test_months: np.ndarray, model_train: np.ndarray, obs_train: np.ndarray,
               x: np.ndarray) -> np.ndarray:  # fmt: skip
    """Quantile-map (days, cells) `x`, one month and cell at a time."""
    out = np.empty_like(x)
    for m in range(1, 13):
        tr, te = train_months == m, test_months == m
        for c in range(x.shape[1]):
            out[te, c] = quantile_map(model_train[tr, c], obs_train[tr, c], x[te, c])
    return out


def run_rain(region: Region) -> Rain:
    obs, lat, lon = load_imd_rain(region.dates)
    shifted = rain_region(region)
    pts = make_points(shifted, lat, lon)
    every = np.arange(len(lat))
    months = region.dates.month.to_numpy()
    train = np.flatnonzero(period(region.dates, TRAIN))[1:]  # the first day has no day before it
    val = np.flatnonzero(period(region.dates, VAL))
    test = np.flatnonzero(period(region.dates, TEST))
    raw = np.maximum(interpolated(shifted, pts, "rain", test), 0.0)

    def mapped_to_obs(model_train: np.ndarray, x: np.ndarray) -> np.ndarray:
        return map_months(months[train], months[test], model_train, obs[train], x)

    mapped = mapped_to_obs(np.maximum(interpolated(shifted, pts, "rain", train), 0.0), raw)

    # Squared error or Tweedie (made for zero-heavy amounts): whichever has the lower RMSE in the tuning years.
    options = {"squared error": {"objective": "regression"},
               "Tweedie": {"objective": "tweedie", "tweedie_variance_power": 1.5}}  # fmt: skip
    tried = {}
    for name, objective in options.items():
        model = fit_lgbm(shifted, pts, obs, None, every, objective)
        pred = np.maximum(predict_grid(model, shifted, pts, val, every, None), 0.0)
        tried[name] = (float(np.sqrt(np.nanmean((pred - obs[val]) ** 2))), model)
        log.info("rain %s: tuning RMSE %.2f", name, tried[name][0])
    best = min(tried, key=lambda k: tried[k][0])

    def predict(model, cells, days=test):
        return np.maximum(predict_grid(model, shifted, pts, days, cells, None), 0.0)

    seen = {"ERA5": raw, "quantile mapping": mapped, "LightGBM": predict(tried[best][1], every)}
    # A mean forecast avoids extremes; mapping it to the observed distribution puts them back.
    seen["LightGBM + quantile mapping"] = mapped_to_obs(predict(tried[best][1], every, train), seen["LightGBM"])
    unseen = {"ERA5": raw, "LightGBM": np.empty_like(raw)}
    folds = blocks_to_folds(pts.lat, pts.lon)
    for k in range(FOLDS):
        held, rest = every[folds == k], every[folds != k]
        model = fit_lgbm(shifted, pts, obs, None, rest, options[best])
        unseen["LightGBM"][:, held] = predict(model, held)
        log.info("rain: fold %d of %d done", k + 1, FOLDS)
    return Rain(pts, obs, test, {"seen": seen, "unseen": unseen}, best)
