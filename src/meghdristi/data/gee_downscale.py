"""Coarse and fine reanalysis over Northeast India and West Bengal for the downscaling study, from Earth Engine.

The plan was to take both from the Copernicus CDS, but its queue delivers about one year of one variable in hours.
Earth Engine holds the same two reanalyses as ready-made daily fields:

* coarse: ERA5, 0.25 degree (``ECMWF/ERA5/DAILY``; ends in July 2020), daily max, min and total rain
* fine: ERA5-Land, 0.1 degree (``ECMWF/ERA5_LAND/DAILY_AGGR``), daily max and min

Both use UTC days, so the two sides match each other. Heights come from GTOPO30. One file per field and
year goes to ``data/raw/gee_downscale/``; files already there are not fetched again.

Earth Engine places ERA5 node (lat, lon) at the top-left corner of its pixel, not the centre. Checked against the CDS
files: that placement matches them to 0.7 degC RMSE (the UTC against IST day difference), the others to 1.7-3.0 degC.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.data import catalog
from meghdristi.data.gee import PROJECT

log = logging.getLogger(__name__)

YEARS = range(2001, 2020)
FILL = -9999.0
ELEVATION = "USGS/GTOPO30"
LICENCE = "Copernicus ERA5 and ERA5-Land, CC-BY 4.0; contains modified Copernicus Climate Change Service information"


@dataclass(frozen=True)
class Grid:
    """A regular lat/lon grid, north to south, described by its points (cell centres or reanalysis nodes)."""

    north: float
    west: float
    step: float
    height: int
    width: int

    @property
    def lat(self) -> np.ndarray:
        return np.round(self.north - self.step * np.arange(self.height), 4)

    @property
    def lon(self) -> np.ndarray:
        return np.round(self.west + self.step * np.arange(self.width), 4)


# The deep-dive box (configs/regions.yaml); the coarse grid has a margin so that interpolation reaches the edges.
FINE = Grid(north=29.5, west=85.8, step=0.1, height=81, width=118)
COARSE = Grid(north=30.25, west=85.25, step=0.25, height=39, width=53)


@dataclass(frozen=True)
class Field:
    collection: str
    band: str
    grid: Grid
    # Where the pixel's edge lies relative to its point, in grid steps: -0.5 for a centred pixel, 0 for ERA5 (above).
    edge: float


FIELDS = {
    "coarse_tmax": Field("ECMWF/ERA5/DAILY", "maximum_2m_air_temperature", COARSE, 0.0),
    "coarse_tmin": Field("ECMWF/ERA5/DAILY", "minimum_2m_air_temperature", COARSE, 0.0),
    "coarse_rain": Field("ECMWF/ERA5/DAILY", "total_precipitation", COARSE, 0.0),
    "fine_tmax": Field("ECMWF/ERA5_LAND/DAILY_AGGR", "temperature_2m_max", FINE, -0.5),
    "fine_tmin": Field("ECMWF/ERA5_LAND/DAILY_AGGR", "temperature_2m_min", FINE, -0.5),
}


def raw_dir() -> Path:
    path = data_dir("raw") / "gee_downscale"
    path.mkdir(parents=True, exist_ok=True)
    return path


def dataset_page(name: str) -> str:
    return f"https://developers.google.com/earth-engine/datasets/catalog/{name.replace('/', '_')}"


def _pixels(image, grid: Grid, edge: float, retries: int = 4) -> np.ndarray:
    """(bands, height, width) values of `image` on `grid`."""
    import ee

    request = {
        "expression": image.toFloat().unmask(FILL),
        "fileFormat": "NUMPY_NDARRAY",
        "grid": {
            "dimensions": {"width": grid.width, "height": grid.height},
            "affineTransform": {
                "scaleX": grid.step, "shearX": 0, "translateX": grid.west + edge * grid.step,
                "shearY": 0, "scaleY": -grid.step, "translateY": grid.north - edge * grid.step,
            },
            "crsCode": "EPSG:4326",
        },
    }  # fmt: skip
    for attempt in range(retries):
        try:
            out = ee.data.computePixels(request)
            break
        except ee.EEException as exc:
            if attempt == retries - 1:
                raise
            log.warning("Earth Engine: %s; retrying", exc)
            time.sleep(20 * (attempt + 1))
    values = np.stack([out[name] for name in out.dtype.names]).astype(np.float32)
    values[values == FILL] = np.nan
    return values


def fetch_year(name: str, year: int) -> Path:
    import ee

    path = raw_dir() / f"{name}_{year}.npz"
    if path.exists():
        return path
    field = FIELDS[name]
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31")
    images = ee.ImageCollection(field.collection).filterDate(f"{year}-01-01", f"{year + 1}-01-01").select(field.band)
    # Short band names: with 366 long ones the array header is bigger than numpy will read.
    stack = images.toBands().rename([f"d{i}" for i in range(len(days))])
    values = _pixels(stack, field.grid, field.edge)
    if len(values) != len(days):
        raise RuntimeError(f"{name} {year}: {len(values)} days, expected {len(days)}")
    values = values * 1000.0 if name.endswith("rain") else values - 273.15  # mm, degC
    tmp = path.with_suffix(".part.npz")
    np.savez_compressed(tmp, values=values.astype(np.float32))
    tmp.replace(path)
    catalog.record(path, source_url=dataset_page(field.collection), licence=LICENCE, version=field.collection,
                   note=f"{field.band}, {year}, deep-dive box")  # fmt: skip
    return path


def fetch_elevation() -> Path:
    """Mean and spread of ground height on a 0.1 degree grid wide enough to average onto the coarse grid."""
    import ee

    path = raw_dir() / "elevation.npz"
    if path.exists():
        return path
    # GTOPO30 (about 1 km) has some 120 points in each 0.1 degree cell: plenty, and far quicker than a 30 m model.
    dem = ee.Image(ELEVATION)
    both = ee.Reducer.mean().combine(ee.Reducer.stdDev(), sharedInputs=True)
    stats = dem.reduceResolution(both, maxPixels=1024).reproject(ee.Projection("EPSG:4326").atScale(11132))
    # Its points line up with the fine grid (multiples of 0.1) and cover every coarse cell.
    wide = Grid(north=COARSE.north + 0.15, west=COARSE.west - 0.15, step=0.1, height=99, width=134)
    values = _pixels(stats, wide, -0.5)
    values[~np.isfinite(values)] = 0.0  # sea
    np.savez_compressed(path, mean=values[0], std=values[1], lat=wide.lat, lon=wide.lon)
    catalog.record(path, source_url=dataset_page(ELEVATION),
                   licence="GTOPO30, U.S. Geological Survey, public domain", version=ELEVATION,
                   note="mean and standard deviation of height, 0.1 degree, deep-dive box")  # fmt: skip
    return path


def fetch_all(years: range = YEARS) -> None:
    import ee

    ee.Initialize(project=PROJECT)
    fetch_elevation()
    for year in years:
        for name in FIELDS:
            t0 = time.time()
            fetch_year(name, year)
            log.info("%s %d ok (%.0f s)", name, year, time.time() - t0)
