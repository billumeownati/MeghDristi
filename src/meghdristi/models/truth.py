"""Observed truth for training and scoring: IMD rain, Tmax and Tmin on the land cells, as (days, cells) arrays.

Applies the IMD QC decisions (reports/imd_qc_notes.md): a cell-year whose total rainfall is exactly 0 mm is zero-filled
missing data and becomes NaN, and a cell that is zero in at least ZERO_ALWAYS_SHARE of the years never gets rain scores.
Nothing else is altered. IMD Tmax/Tmin are 1 degree products, so they are smooth over mountains; scores for those
variables carry that limit (see the elevation strata in the scorecard).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.data.cube import open_cube
from meghdristi.data.imd_qc import ZERO_ALWAYS_SHARE

log = logging.getLogger(__name__)

VARIABLES = ("rain", "tmax", "tmin")
DEEP_DIVE_BOX = (85.8, 21.5, 97.5, 29.5)  # west, south, east, north: Northeast India + West Bengal


@dataclass
class Truth:
    dates: pd.DatetimeIndex
    cells: pd.DataFrame  # cell_id (0..n-1, row order), lat, lon, elev_mean
    data: dict[str, np.ndarray]  # variable -> float32 (days, cells), NaN = missing

    def deep_dive_mask(self) -> np.ndarray:
        w, s, e, n = DEEP_DIVE_BOX
        c = self.cells
        return ((c["lon"] >= w) & (c["lon"] <= e) & (c["lat"] >= s) & (c["lat"] <= n)).to_numpy()

    def elevation_bands(self) -> dict[str, np.ndarray]:
        elev = self.cells["elev_mean"].to_numpy()
        return {"below 200 m": elev < 200, "200-1000 m": (elev >= 200) & (elev < 1000), "above 1000 m": elev >= 1000}


def load_truth(start: str = "1981-01-01", end: str = "2025-12-31", variables: tuple[str, ...] = VARIABLES) -> Truth:
    ds = open_cube("imd")
    cid = ds["cell_id"].values
    iy, ix = np.nonzero(cid >= 0)
    order = np.argsort(cid[iy, ix])
    iy, ix = iy[order], ix[order]
    n_cells = len(iy)
    dates = pd.DatetimeIndex(ds["time"].sel(time=slice(start, end)).values)
    feats = pd.read_parquet(data_dir("interim") / "static_features.parquet").sort_values("cell_id")
    cells = feats[["cell_id", "lat", "lon", "elev_mean"]].reset_index(drop=True)
    if len(cells) != n_cells:
        raise ValueError(f"static features have {len(cells)} cells, the cube has {n_cells}")

    data: dict[str, np.ndarray] = {}
    for var in variables:
        out = np.empty((len(dates), n_cells), dtype=np.float32)
        pos = 0
        for year in sorted(set(dates.year)):
            first, last = dates[dates.year == year][[0, -1]]
            block = ds[var].sel(time=slice(first, last)).values
            block = block[:, iy, ix]
            out[pos : pos + len(block)] = block
            pos += len(block)
        data[var] = out
        log.info("loaded %s: %s", var, out.shape)
    if "rain" in data:
        _mask_zero_filled(data["rain"], dates)
    return Truth(dates=dates, cells=cells, data=data)


def _mask_zero_filled(rain: np.ndarray, dates: pd.DatetimeIndex) -> None:
    """In place: whole-year 0 mm cell-years become NaN; cells that are zero almost every year become all NaN."""
    years = np.asarray(dates.year)
    uniq = np.unique(years)
    zero = np.zeros((len(uniq), rain.shape[1]), dtype=bool)
    for i, year in enumerate(uniq):
        block = rain[years == year]
        has_data = np.isfinite(block).any(axis=0)
        zero[i] = has_data & (np.nansum(block, axis=0) == 0)
    for i, year in enumerate(uniq):
        rain[np.ix_(years == year, zero[i])] = np.nan
    always = zero.mean(axis=0) >= ZERO_ALWAYS_SHARE
    rain[:, always] = np.nan
    log.info("rain: %d zero-filled cell-years masked, %d cells dropped", int(zero.sum()), int(always.sum()))
