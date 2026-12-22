"""Heat-wave, cold-wave and heavy-rain risk from the P10/P50/P90 forecast, using IMD's station criteria.

A risk level says how likely it is that a place-day meets the criterion, read straight off the three quantiles:

    0  unlikely     under 10% (even the bad-case quantile stays on the safe side of the threshold)
    1  possible     10-50%
    2  likely       50-90%
    3  very likely  90% or more

Criteria (IMD; "departure" is against this project's 1981-2018 climatology of the IMD grid, not IMD's 1991-2020 normal):

* heat wave: max temperature at least 40 C (coast 37 C) with departure +4.5 C or more, or at least 45 C
* cold wave: min temperature at most 10 C with departure -4.5 C or lower, or at most 4 C;
  coast: at most 15 C with departure -4.5 C or lower
* heavy rain: 64.5 mm or more in the day

IMD declares a wave only when two stations in a subdivision meet the criterion on two days running; here every cell and
day is judged on its own, so this flags *conditions*, not declarations. Hill-station rules are not needed because no
MeghDristi temperature is produced at or above 1,000 m.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from meghdristi.config import project_root

HEAVY_RAIN_MM = 64.5
COAST_KM = 50.0
# hazard -> (variable the quantiles belong to, product name in the database)
HAZARDS = {"heat": ("tmax", "risk_heat"), "cold": ("tmin", "risk_cold"), "rain": ("rain", "risk_rain")}
# Where the mainland coastline begins and ends on the outline (Sundarbans, Kanyakumari, Sir Creek), lon/lat.
_COAST_POINTS = ((89.05, 21.65), (77.55, 8.08), (68.2, 23.6))


def thresholds(hazard: str, clim: np.ndarray, coastal: np.ndarray) -> np.ndarray:
    """The value each place-day has to reach (heat, rain) or fall to (cold). `clim` is that day's normal."""
    if hazard == "heat":
        return np.minimum(np.maximum(np.where(coastal, 37.0, 40.0), clim + 4.5), 45.0)
    if hazard == "cold":
        return np.where(coastal, np.minimum(15.0, clim - 4.5), np.clip(clim - 4.5, 4.0, 10.0))
    if hazard == "rain":
        return np.full(np.shape(clim), HEAVY_RAIN_MM)
    raise ValueError(f"unknown hazard {hazard!r}")


def levels(hazard: str, q: np.ndarray, clim: np.ndarray, coastal: np.ndarray) -> np.ndarray:
    """Risk level 0-3 per place from q = (P10, P50, P90) stacked on the first axis. NaN where there is no forecast."""
    thr = thresholds(hazard, clim, coastal)
    p10, p50, p90 = q
    with np.errstate(invalid="ignore"):
        low_tail = hazard == "cold"  # for cold the dangerous tail is the low one
        met = (p10 <= thr, p50 <= thr, p90 <= thr) if low_tail else (p90 >= thr, p50 >= thr, p10 >= thr)
    out = met[0].astype(np.float32) + met[1] + met[2]
    out[~(np.isfinite(p10) & np.isfinite(p50) & np.isfinite(p90) & np.isfinite(thr))] = np.nan
    return out


def _coastline(boundaries: Path) -> np.ndarray:
    """(n, 2) lon/lat vertices of the mainland coast and of every island, from the website's India outline."""
    features = json.loads(boundaries.read_text(encoding="utf-8"))["features"]
    geom = next(f["geometry"] for f in features if f["properties"].get("kind") == "outline")
    polygons = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    rings = sorted((np.asarray(p[0], dtype=float) for p in polygons), key=len, reverse=True)
    mainland, islands = rings[0], rings[1:]
    east, tip, west = (int(np.argmin(((mainland - np.array(p)) ** 2).sum(axis=1))) for p in _COAST_POINTS)
    lo, hi = sorted((east, west))
    arc = mainland[lo : hi + 1]
    if not lo <= tip <= hi:  # the other way round the ring
        arc = np.concatenate([mainland[hi:], mainland[: lo + 1]])
    return np.concatenate([arc, *islands])


def coastal_mask(lat: np.ndarray, lon: np.ndarray, boundaries: Path | None = None, km: float = COAST_KM) -> np.ndarray:
    """True for points within `km` of the coast."""
    coast = _coastline(boundaries or project_root() / "web" / "public" / "data" / "india-boundaries.json")
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    near = np.empty(len(lat), dtype=bool)
    for i in range(0, len(lat), 500):
        dy = (lat[i : i + 500, None] - coast[None, :, 1]) * 111.2
        dx = (lon[i : i + 500, None] - coast[None, :, 0]) * 111.2 * np.cos(np.radians(lat[i : i + 500, None]))
        near[i : i + 500] = (dx**2 + dy**2).min(axis=1) <= km**2
    return near
