"""Yearly humid-heat and rainfall figures from ERA5-Land on the IMD 0.25 degree grid, worked out on Earth Engine.

Earth Engine reduces each year of daily fields to a handful of numbers per grid point, so only those are downloaded
(about 1 MB a year). One file per year goes to ``data/raw/gee_heat/``; files already there are not fetched again.

Wet-bulb temperature is Stull's (2011) formula from air temperature and relative humidity. The daily highest value
is estimated from the day's highest temperature and its mean dew point (dew point moves little through a day). The
formula assumes pressure near sea level, so use it for low ground only. Days are UTC days.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np

from meghdristi.config import data_dir
from meghdristi.data import catalog
from meghdristi.data.gee import PROJECT
from meghdristi.data.gee_downscale import LICENCE, Grid, _pixels, dataset_page

log = logging.getLogger(__name__)

COLLECTION = "ECMWF/ERA5_LAND/DAILY_AGGR"
YEARS = range(1951, 2026)
# The IMD 0.25 degree grid: 6.5-38.5 N, 66.5-100.0 E.
GRID = Grid(north=38.5, west=66.5, step=0.25, height=129, width=135)
HOT_SEASON = (4, 9)  # April to September
# The bands of each yearly file, in order.
BANDS = (
    "tw_max",  # highest daily wet-bulb of the year, degC
    "tw_season",  # mean daily highest wet-bulb, April-September, degC
    "tw28",  # days with wet-bulb of 28 degC or more
    "tw30",  # days with wet-bulb of 30 degC or more
    "t40",  # days with air temperature of 40 degC or more
    "rain",  # total precipitation, mm
    "rain_jjas",  # June-September precipitation, mm
    "r64",  # days with 64.5 mm or more
    "r100",  # days with 100 mm or more
    "r150",  # days with 150 mm or more
    "days",  # days present
)
STULL = (
    "t * atan(0.151977 * sqrt(rh + 8.313659)) + atan(t + rh) - atan(rh - 1.676331)"
    " + 0.00391838 * rh ** 1.5 * atan(0.023101 * rh) - 4.686035"
)
SATURATION = "6.112 * exp(17.62 * x / (243.12 + x))"  # Magnus, hPa


def raw_dir() -> Path:
    path = data_dir("raw") / "gee_heat"
    path.mkdir(parents=True, exist_ok=True)
    return path


def year_image(year: int):
    """One image with BANDS for a calendar year."""
    import ee

    def daily(img):
        t = img.select("temperature_2m_max").subtract(273.15)
        td = img.select("dewpoint_temperature_2m").subtract(273.15)
        rh = td.expression(SATURATION, {"x": td}).divide(t.expression(SATURATION, {"x": t})).multiply(100).clamp(5, 99)
        tw = t.expression(STULL, {"t": t, "rh": rh}).rename("tw")
        rain = img.select("total_precipitation_sum").multiply(1000).max(0).rename("rain")
        return ee.Image.cat(
            [
                tw,
                tw.gte(28).rename("tw28"),
                tw.gte(30).rename("tw30"),
                t.gte(40).rename("t40"),
                rain,
                rain.gte(64.5).rename("r64"),
                rain.gte(100).rename("r100"),
                rain.gte(150).rename("r150"),
                t.multiply(0).add(1).rename("days"),
            ]
        ).copyProperties(img, ["system:time_start"])

    days = ee.ImageCollection(COLLECTION).filterDate(f"{year}-01-01", f"{year + 1}-01-01").map(daily)
    totals = days.select(["tw28", "tw30", "t40", "rain", "r64", "r100", "r150", "days"]).sum()
    season = days.filter(ee.Filter.calendarRange(*HOT_SEASON, "month")).select("tw").mean()
    jjas = days.filter(ee.Filter.calendarRange(6, 9, "month")).select("rain").sum()
    highest = days.select("tw").max()
    parts = {
        "tw_max": highest,
        "tw_season": season,
        "rain_jjas": jjas,
        **{n: totals.select(n) for n in ("tw28", "tw30", "t40", "rain", "r64", "r100", "r150", "days")},
    }
    return ee.Image.cat([parts[name].rename(name) for name in BANDS])


def fetch_year(year: int) -> Path:
    path = raw_dir() / f"annual_{year}.npz"
    if path.exists():
        return path
    values = _pixels(year_image(year), GRID, -0.5)
    tmp = path.with_suffix(".part.npz")
    np.savez_compressed(tmp, values=values.astype(np.float32), bands=np.array(BANDS))
    tmp.replace(path)
    catalog.record(path, source_url=dataset_page(COLLECTION), licence=LICENCE, version=COLLECTION,
                   note=f"yearly humid-heat and rain figures, {year}")  # fmt: skip
    return path


def fetch_all(years: range = YEARS) -> None:
    import ee

    ee.Initialize(project=PROJECT)
    for year in years:
        t0 = time.time()
        fetch_year(year)
        log.info("%d ok (%.0f s)", year, time.time() - t0)
