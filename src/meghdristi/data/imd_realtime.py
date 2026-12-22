"""IMD's near-real-time daily grids, used to check forecasts after the fact.

Rain is on the same 0.25 degree grid as the yearly product. Temperature comes on a 0.5 degree grid, finer than the
1 degree yearly product the models were trained on. These are early values from fewer stations than the yearly files.

One file per day and variable is kept under data/raw/imd_realtime/<variable>/.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from meghdristi.config import data_dir

log = logging.getLogger(__name__)

VARIABLES = ("rain", "tmax", "tmin")
BASE_URL = "https://imdpune.gov.in/cmpg/Realtimedata/"
ENDPOINTS = {"rain": ("Rainfall/rain.php", "rain"), "tmax": ("max/max.php", "max"), "tmin": ("min/min.php", "min")}
PAUSE_S = 0.2
GIVE_UP_AFTER = 10  # consecutive failures: the server is unreachable, not just missing a day


@dataclass(frozen=True)
class Grid:
    lat0: float
    lon0: float
    step: float
    nlat: int
    nlon: int
    missing: float  # values at or beyond this mark "no data"


GRIDS = {
    "rain": Grid(6.5, 66.5, 0.25, 129, 135, -999.0),
    "tmax": Grid(7.5, 67.5, 0.5, 61, 61, 99.9),
    "tmin": Grid(7.5, 67.5, 0.5, 61, 61, 99.9),
}


def folder(var: str) -> Path:
    d = data_dir("raw") / "imd_realtime" / var
    d.mkdir(parents=True, exist_ok=True)
    return d


def path_for(var: str, day: pd.Timestamp) -> Path:
    """Where a day is kept (the file names match imdlib's)."""
    name = {"rain": f"rain_ind0.25_{day:%y_%m_%d}", "tmax": f"max{day:%d%m%Y}", "tmin": f"min{day:%d%m%Y}"}[var]
    return folder(var) / f"{name}.grd"


def fetch_day(var: str, day: pd.Timestamp, client: httpx.Client) -> bool:
    """Download one day unless it is already on disk. False if IMD does not (yet) serve it."""
    path = path_for(var, day)
    if path.exists():
        return True
    endpoint, field = ENDPOINTS[var]
    try:
        reply = client.post(BASE_URL + endpoint, data={field: f"{day:%d%m%Y}"})
        reply.raise_for_status()
    except httpx.HTTPError as exc:
        log.debug("%s %s: %s", var, day.date(), exc)
        return False
    g = GRIDS[var]
    if len(reply.content) != g.nlat * g.nlon * 4:  # an empty or error page for a day not published
        return False
    path.write_bytes(reply.content)
    return True


def fetch(start: str, end: str, variables: tuple[str, ...] = VARIABLES) -> dict[str, list[str]]:
    """Download the days not already on disk. Returns {variable: days IMD did not serve}."""
    return fetch_days(pd.date_range(start, end, freq="D"), variables)


def fetch_days(days: pd.DatetimeIndex, variables: tuple[str, ...] = VARIABLES) -> dict[str, list[str]]:
    missing: dict[str, list[str]] = {}
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for var in variables:
            missing[var] = []
            failures = 0
            for day in days:
                if path_for(var, day).exists():
                    continue
                if fetch_day(var, day, client):
                    failures = 0
                else:
                    missing[var].append(f"{day:%Y-%m-%d}")
                    failures += 1
                    if failures >= GIVE_UP_AFTER:
                        log.warning("%s: %d days in a row failed, stopping at %s", var, failures, day.date())
                        break
                time.sleep(PAUSE_S)
            log.info("%s: %d days not available", var, len(missing[var]))
    return missing


def read_day(var: str, day: pd.Timestamp) -> np.ndarray | None:
    """(nlat, nlon) array with NaN for no data, or None if the day is not on disk."""
    path = path_for(var, day)
    if not path.exists():
        return None
    g = GRIDS[var]
    a = np.fromfile(path, dtype="<f4")
    if a.size != g.nlat * g.nlon:
        log.warning("%s has the wrong size, ignored", path.name)
        return None
    a = a.reshape(g.nlat, g.nlon).astype(np.float64)
    bad = a <= g.missing if g.missing < 0 else a >= g.missing - 0.01
    a[bad] = np.nan
    return a


def at_points(
    var: str, days: pd.DatetimeIndex, lat: np.ndarray, lon: np.ndarray, half_width: float = 0.0
) -> np.ndarray:
    """(days, points) values at the node nearest each point; NaN where the day or the value is missing.

    With `half_width` > 0, the mean of every node within that many degrees of the point instead (used to bring the
    0.5 degree temperatures to the footprint of the 1 degree product).
    """
    g = GRIDS[var]
    iy = np.rint((lat - g.lat0) / g.step).astype(int)
    ix = np.rint((lon - g.lon0) / g.step).astype(int)
    reach = int(round(half_width / g.step))
    out = np.full((len(days), len(lat)), np.nan)
    for i, day in enumerate(days):
        grid = read_day(var, day)
        if grid is None:
            continue
        total, count = np.zeros(len(lat)), np.zeros(len(lat))
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                y, x = iy + dy, ix + dx
                inside = (y >= 0) & (y < g.nlat) & (x >= 0) & (x < g.nlon)
                v = np.where(inside, grid[np.clip(y, 0, g.nlat - 1), np.clip(x, 0, g.nlon - 1)], np.nan)
                ok = np.isfinite(v)
                total[ok] += v[ok]
                count[ok] += 1
        with np.errstate(invalid="ignore"):
            out[i] = total / count
    return out
