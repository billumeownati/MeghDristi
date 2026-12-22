"""Raw ECMWF IFS forecasts (Open-Meteo Previous Runs) as a baseline, and a linear post-processing (ridge MOS) on top.

The archive holds `lead` = d for the forecast issued d days before the valid day, aggregated to IST days, at the
~100 locations pulled so far (data/raw/openmeteo/previous_runs). Locations sit on IMD cell centres, so the truth for a
location is the IMD value of that cell.

Ridge MOS predicts the standardised anomaly of the observation from the standardised anomaly of the raw forecast
(plus its seasonal modulation and an elevation interaction) and the last observed anomaly. It is refitted for each
test month on earlier data only (rolling origin, with the embargo of `evaluation.splits`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.evaluation.splits import EMBARGO_DAYS, rolling_origin_months
from meghdristi.models.baselines import TWO_PI, solve_ridge

MOS_LAMBDA = 10.0  # fixed: the NWP window is too short for a separate tuning period
MOS_MIN_TRAIN_DAYS = 120
LEADS = tuple(range(1, 8))


@dataclass
class NwpData:
    dates: pd.DatetimeIndex  # continuous valid days
    cell_ids: np.ndarray  # (locations,) row index into the truth cells
    elevation_m: np.ndarray  # (locations,)
    values: dict[tuple[str, int], np.ndarray]  # (variable, lead) -> float32 (dates, locations)

    def upto(self, last: pd.Timestamp) -> NwpData:
        """Only the days up to `last`. Forecasts newer than the observations must not be paired with older ones."""
        n = int(self.dates.searchsorted(last, side="right"))
        values = {k: v[:n] for k, v in self.values.items()}
        return NwpData(self.dates[:n], self.cell_ids, self.elevation_m, values)


def load_nwp(cells: pd.DataFrame, variables: tuple[str, ...] = ("rain", "tmax", "tmin")) -> NwpData:
    """Read all cached months; keep locations that sit on a land cell of `cells` (cell_id, lat, lon)."""
    folder = data_dir("raw") / "openmeteo" / "previous_runs"
    frames = [pd.read_parquet(p) for p in sorted(folder.glob("*.parquet"))]
    if not frames:
        raise FileNotFoundError(f"no Open-Meteo files in {folder}; run `meghdristi data openmeteo`")
    df = pd.concat(frames, ignore_index=True)
    locs = pd.read_csv(data_dir("interim") / "locations.csv")
    key = {(round(r.lat, 2), round(r.lon, 2)): int(r.cell_id) for r in cells.itertuples()}
    locs["cell_id"] = [key.get((round(a, 2), round(b, 2)), -1) for a, b in zip(locs["lat"], locs["lon"], strict=True)]
    locs = locs[locs["cell_id"] >= 0]
    df = df[df["loc_id"].isin(locs["loc_id"])]
    loc_ids = np.sort(df["loc_id"].unique())
    dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    elev = df.groupby("loc_id")["elev_m"].first().reindex(loc_ids).to_numpy()
    cell_ids = locs.set_index("loc_id").loc[loc_ids, "cell_id"].to_numpy()
    values: dict[tuple[str, int], np.ndarray] = {}
    for lead in LEADS:
        sub = df[df["lead"] == lead]
        for var in variables:
            wide = sub.pivot(index="date", columns="loc_id", values=var).reindex(index=dates, columns=loc_ids)
            values[(var, lead)] = wide.to_numpy(dtype=np.float32)
    return NwpData(dates=dates, cell_ids=cell_ids, elevation_m=elev, values=values)


def mos_features(z_nwp: np.ndarray, z_src: np.ndarray, elev_z: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    """(days, locations, 8): intercept, raw-forecast anomaly (alone, by season, by elevation), last anomaly, season."""
    phase = TWO_PI * (np.asarray(dates.dayofyear, dtype=float) - 1.0) / 365.25
    c, s = np.cos(phase)[:, None], np.sin(phase)[:, None]
    out = np.empty((*z_nwp.shape, 8), dtype=np.float64)
    out[..., 0] = 1.0
    out[..., 1] = z_nwp
    out[..., 2] = z_nwp * c
    out[..., 3] = z_nwp * s
    out[..., 4] = z_nwp * elev_z[None, :]
    out[..., 5] = z_src
    out[..., 6] = np.broadcast_to(c, z_nwp.shape)
    out[..., 7] = np.broadcast_to(s, z_nwp.shape)
    return out


def ridge_mos(
    dates: pd.DatetimeIndex,
    obs: np.ndarray,
    nwp: np.ndarray,
    clim: np.ndarray,
    sigma: np.ndarray,
    z_src: np.ndarray,
    elevation_m: np.ndarray,
    lead: int,
    first_test_month: str,
    last_test_month: str,
    non_negative: bool,
) -> np.ndarray:
    """Rolling-origin ridge MOS. Arrays are (dates, locations) on the NWP calendar; NaN outside the test months."""
    elev_z = (elevation_m - np.nanmean(elevation_m)) / max(float(np.nanstd(elevation_m)), 1.0)
    with np.errstate(invalid="ignore"):
        z_nwp = (nwp - clim) / sigma
        z_obs = (obs - clim) / sigma
    x_all = mos_features(z_nwp, z_src, elev_z, dates)
    pred = np.full(obs.shape, np.nan, dtype=np.float32)
    for _month, train, test in rolling_origin_months(dates, first_test_month, last_test_month, lead, EMBARGO_DAYS):
        xt, yt = x_all[train].reshape(-1, 8), z_obs[train].reshape(-1)
        ok = np.isfinite(yt) & np.isfinite(xt).all(axis=1)
        if ok.sum() < MOS_MIN_TRAIN_DAYS * 10:
            continue
        xt, yt = xt[ok], yt[ok]
        w = solve_ridge(xt.T @ xt, xt.T @ yt, MOS_LAMBDA, len(yt))
        zhat = x_all[test] @ w
        out = clim[test] + zhat * sigma[test]
        pred[test] = np.maximum(out, 0.0) if non_negative else out
    return pred


def bias_corrected(
    dates: pd.DatetimeIndex,
    obs: np.ndarray,
    nwp: np.ndarray,
    lead: int,
    first_test_month: str,
    last_test_month: str,
    non_negative: bool,
) -> np.ndarray:
    """Raw forecast minus the mean error of each location over earlier months (rolling origin, same embargo).

    This is the simplest possible post-processing. It matters because IMD's 1 degree temperatures differ from the
    model's 0.25 degree 2 m temperatures by a near-constant amount at a given place (a height effect), which has
    nothing to do with forecast skill.
    """
    pred = np.full(obs.shape, np.nan, dtype=np.float32)
    for _month, train, test in rolling_origin_months(dates, first_test_month, last_test_month, lead, EMBARGO_DAYS):
        err = nwp[train] - obs[train]
        if np.isfinite(err).any(axis=1).sum() < MOS_MIN_TRAIN_DAYS:
            continue
        out = nwp[test] - np.nanmean(err, axis=0)[None, :]
        pred[test] = np.maximum(out, 0.0) if non_negative else out
    return pred
