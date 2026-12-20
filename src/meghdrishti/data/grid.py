"""The IMD 0.25° land grid: which cells exist, exported for the website.

The IMD rainfall product is NaN outside India's land area, so the set of cells that are ever valid is the
land mask used for every gridded product and for the website's `cells` table.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import xarray as xr

from meghdrishti.config import data_dir, project_root


def land_cells(da: xr.DataArray) -> np.ndarray:
    """Return an (n, 2) array of [lat, lon] cell centres where da has any valid value over time."""
    valid = da.notnull().any("time").transpose("lat", "lon").values
    lat_idx, lon_idx = np.nonzero(valid)
    return np.column_stack([da["lat"].values[lat_idx], da["lon"].values[lon_idx]])


def export_cells_json(year: int = 2023, out: Path | None = None) -> Path:
    """Write web/data/cells.json from one year of IMD rainfall (ordered by lat, then lon)."""
    src = data_dir("interim") / "imd" / "rain" / f"{year}.nc"
    with xr.open_dataset(src) as ds:
        cells = land_cells(ds["rain"].load())
    payload = {
        "resolution": 0.25,
        "count": int(len(cells)),
        "lat": [round(float(v), 2) for v in cells[:, 0]],
        "lon": [round(float(v), 2) for v in cells[:, 1]],
    }
    out = out or project_root() / "web" / "data" / "cells.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return out
