"""Training locations for the forecasting track (docs/BLUEPRINT.md §3.2).

First version: farthest-point sampling over the IMD land cells, which spreads points evenly in space.
Stratification by elevation band and distance to coast is added once the DEM features exist (Day 3).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from meghdristi.config import data_dir
from meghdristi.data.grid import land_cells


def farthest_point_sample(cells: np.ndarray, n: int) -> np.ndarray:
    """Pick n row indices of `cells` ([lat, lon] rows) so that points are spread out. Deterministic.

    Returned in selection order, so the first k indices are the best-spread k-subset (staged downloads).

    Longitude is scaled by cos(mean latitude) so that distances are roughly isotropic over India.
    """
    if n >= len(cells):
        return np.arange(len(cells))
    scale = np.cos(np.deg2rad(cells[:, 0].mean()))
    xy = np.column_stack([cells[:, 0], cells[:, 1] * scale])
    # Start from the cell closest to the centroid so the result does not depend on array order quirks.
    first = int(np.argmin(((xy - xy.mean(axis=0)) ** 2).sum(axis=1)))
    chosen = [first]
    dist = ((xy - xy[first]) ** 2).sum(axis=1)
    for _ in range(n - 1):
        nxt = int(np.argmax(dist))
        chosen.append(nxt)
        dist = np.minimum(dist, ((xy - xy[nxt]) ** 2).sum(axis=1))
    return np.array(chosen)  # selection order: every prefix is itself a well-spread subset


def build_locations(n: int = 500, year: int = 2023, out: Path | None = None) -> Path:
    """Write data/interim/locations.csv with columns loc_id, lat, lon."""
    src = data_dir("interim") / "imd" / "rain" / f"{year}.nc"
    with xr.open_dataset(src) as ds:
        cells = land_cells(ds["rain"].load())
    picked = cells[farthest_point_sample(cells, n)]
    df = pd.DataFrame({"loc_id": range(len(picked)), "lat": picked[:, 0], "lon": picked[:, 1]})
    out = out or data_dir("interim") / "locations.csv"
    df.to_csv(out, index=False)
    return out
