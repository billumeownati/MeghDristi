"""Static per-cell geospatial features from Google Earth Engine (blueprint §4.5).

One row per IMD 0.25° land cell (the order of web/data/cells.json, `cell_id` = row index):

terrain      elev_mean/std/min/max (m), slope_mean (deg), aspect_sin/cos, tpi25 (cell mean elevation minus the
             mean within 25 km of the cell centre; positive = ridge, negative = valley)
land cover   lc_<class> fractions from ESA WorldCover v200 (2021, 10 m, summarised at 100 m)
built-up     ghsl_built_frac from GHSL built-up surface 2020 (100 m)
vegetation   ndvi_mean, ndvi_jjas (MODIS MOD13A2, 2015-2024 climatology)
land temp    lst_day_mean, lst_day_mam (deg C; MODIS MOD11A2 daytime, 2015-2024, Mar-May = pre-monsoon)

Results are cached per (group, batch) in data/raw/gee/, so the export is resumable. Attribution: Copernicus DEM
GLO-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU
and ESA; ESA WorldCover 2021 (CC BY 4.0); JRC GHSL (CC BY 4.0); MODIS (NASA, public domain).
"""

from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path

import pandas as pd

from meghdristi.config import data_dir, project_root
from meghdristi.data import catalog

log = logging.getLogger(__name__)

PROJECT = "meghdristi"
DEM = "COPERNICUS/DEM/GLO30_2024_1"  # replaces the deprecated COPERNICUS/DEM/GLO30
WORLDCOVER = "ESA/WorldCover/v200"
GHSL = "JRC/GHSL/P2023A/GHS_BUILT_S"
NDVI = "MODIS/061/MOD13A2"
LST = "MODIS/061/MOD11A2"
BATCH = 250
HALF = 0.125
LICENCE = "Mixed, see src/meghdristi/data/gee.py docstring (Copernicus DEM, ESA WorldCover CC BY 4.0, GHSL, MODIS)"

LC_CLASSES = {
    10: "tree", 20: "shrub", 30: "grass", 40: "crop", 50: "built",
    60: "bare", 70: "snow", 80: "water", 90: "wetland", 95: "mangrove", 100: "moss",
}  # fmt: skip


def cells_frame() -> pd.DataFrame:
    """The land-cell table (cell_id, lat, lon) in web/data/cells.json order."""
    raw = json.loads((project_root() / "web" / "data" / "cells.json").read_text(encoding="utf-8"))
    return pd.DataFrame({"cell_id": range(raw["count"]), "lat": raw["lat"], "lon": raw["lon"]})


def histogram_to_fractions(hist: dict[str, float] | None) -> dict[str, float]:
    """WorldCover class histogram -> {lc_<class>: fraction}. Every class is present; empty input gives zeros."""
    hist = hist or {}
    total = float(sum(hist.values()))
    out = {f"lc_{name}": 0.0 for name in LC_CLASSES.values()}
    if total <= 0:
        return out
    for code, count in hist.items():
        name = LC_CLASSES.get(int(float(code)))
        if name:
            out[f"lc_{name}"] = float(count) / total
    return out


def _cell_collection(chunk: pd.DataFrame):
    import ee

    feats = [
        ee.Feature(
            ee.Geometry.Rectangle([r.lon - HALF, r.lat - HALF, r.lon + HALF, r.lat + HALF], "EPSG:4326", False),
            {"cell_id": int(r.cell_id)},
        )
        for r in chunk.itertuples()
    ]
    return ee.FeatureCollection(feats)


def _rows(fc, props: list[str]) -> list[dict]:
    info = fc.select(["cell_id", *props], None, False).getInfo()
    return [f["properties"] for f in info["features"]]


def _dem_mosaic():
    """DEM mosaic that keeps the native 30 m projection (a plain mosaic has none, so slope/aspect come back empty)."""
    import ee

    coll = ee.ImageCollection(DEM).select("DEM")
    return coll.mosaic().setDefaultProjection(coll.first().projection())


def _group_terrain_dem(fc):
    import ee

    dem = _dem_mosaic()
    reducer = (
        ee.Reducer.mean()
        .combine(ee.Reducer.stdDev(), sharedInputs=True)
        .combine(ee.Reducer.min(), sharedInputs=True)
        .combine(ee.Reducer.max(), sharedInputs=True)
    )
    out = dem.reduceRegions(fc, reducer, scale=250)
    out = out.map(
        lambda f: f.set(
            {
                "elev_mean": f.get("mean"), "elev_std": f.get("stdDev"),
                "elev_min": f.get("min"), "elev_max": f.get("max"),
            }
        )  # fmt: skip
    )
    return out, ["elev_mean", "elev_std", "elev_min", "elev_max"]


def _group_terrain_slope(fc):
    import ee

    dem = _dem_mosaic()
    slope = ee.Terrain.slope(dem).rename("slope_mean")
    asp = ee.Terrain.aspect(dem).multiply(math.pi / 180)
    img = slope.addBands(asp.sin().rename("aspect_sin")).addBands(asp.cos().rename("aspect_cos"))
    return img.reduceRegions(fc, ee.Reducer.mean(), scale=250), ["slope_mean", "aspect_sin", "aspect_cos"]


def _group_tpi(fc):
    import ee

    dem = _dem_mosaic()
    wide = fc.map(lambda f: ee.Feature(f.geometry().centroid(1).buffer(25000), {"cell_id": f.get("cell_id")}))
    out = dem.reduceRegions(wide, ee.Reducer.mean(), scale=500).map(lambda f: f.set("elev_r25", f.get("mean")))
    return out, ["elev_r25"]


def _group_landcover(fc):
    import ee

    wc = ee.ImageCollection(WORLDCOVER).first().select("Map")
    out = wc.reduceRegions(fc, ee.Reducer.frequencyHistogram(), scale=100)
    return out, ["histogram"]


def _group_built(fc):
    import ee

    img = ee.ImageCollection(GHSL).filter(ee.Filter.eq("system:index", "2020")).first().select("built_surface")
    out = img.reduceRegions(fc, ee.Reducer.mean(), scale=100).map(lambda f: f.set("ghsl_mean_m2", f.get("mean")))
    return out, ["ghsl_mean_m2"]


def _group_modis(fc):
    import ee

    start, end = "2015-01-01", "2025-01-01"
    ndvi = ee.ImageCollection(NDVI).filterDate(start, end).select("NDVI")
    ndvi_all = ndvi.mean().multiply(0.0001).rename("ndvi_mean")
    ndvi_jjas = ndvi.filter(ee.Filter.calendarRange(6, 9, "month")).mean().multiply(0.0001).rename("ndvi_jjas")
    lst = ee.ImageCollection(LST).filterDate(start, end).select("LST_Day_1km")
    lst_all = lst.mean().multiply(0.02).subtract(273.15).rename("lst_day_mean")
    lst_mam = (
        lst.filter(ee.Filter.calendarRange(3, 5, "month")).mean().multiply(0.02).subtract(273.15).rename("lst_day_mam")
    )
    img = ndvi_all.addBands(ndvi_jjas).addBands(lst_all).addBands(lst_mam)
    props = ["ndvi_mean", "ndvi_jjas", "lst_day_mean", "lst_day_mam"]
    return img.reduceRegions(fc, ee.Reducer.mean(), scale=1000), props


GROUPS = {
    "dem": _group_terrain_dem,
    "slope": _group_terrain_slope,
    "tpi": _group_tpi,
    "landcover": _group_landcover,
    "built": _group_built,
    "modis": _group_modis,
}


def fetch_batch(group: str, batch_index: int, cells: pd.DataFrame, retries: int = 4) -> Path:
    """Run one group for one batch of cells (cached). Returns the cache file."""
    import ee

    out = data_dir("raw") / "gee" / group / f"batch_{batch_index:03d}.json"
    if out.exists():
        return out
    chunk = cells.iloc[batch_index * BATCH : (batch_index + 1) * BATCH]
    for attempt in range(1, retries + 1):
        try:
            fc, props = GROUPS[group](_cell_collection(chunk))
            rows = _rows(fc, props)
            break
        except ee.EEException as exc:
            log.warning("%s batch %d attempt %d failed: %s", group, batch_index, attempt, str(exc)[:160])
            if attempt == retries:
                raise
            time.sleep(10 * attempt)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.part")
    tmp.write_text(json.dumps(rows), encoding="utf-8")
    tmp.replace(out)
    note = f"cells batch {batch_index}"
    catalog.record(out, source_url=f"earthengine:{group}", licence=LICENCE, version="GEE", note=note)
    return out


def assemble(cells: pd.DataFrame) -> pd.DataFrame:
    """Combine every cached batch into one table with one row per cell."""
    root = data_dir("raw") / "gee"
    frames = []
    for group in GROUPS:
        rows: list[dict] = []
        for f in sorted((root / group).glob("batch_*.json")):
            rows += json.loads(f.read_text(encoding="utf-8"))
        if not rows:
            continue
        df = pd.DataFrame(rows).set_index("cell_id")
        if group == "landcover":
            frac = pd.DataFrame([histogram_to_fractions(h) for h in df["histogram"]], index=df.index)
            df = frac
        elif group == "built":
            df = pd.DataFrame({"ghsl_built_frac": (df["ghsl_mean_m2"] / 10000.0).clip(0, 1)})
        frames.append(df)
    table = pd.concat(frames, axis=1)
    if {"elev_mean", "elev_r25"} <= set(table.columns):
        table["tpi25"] = table["elev_mean"] - table.pop("elev_r25")
    return cells.set_index("cell_id").join(table).reset_index()


def export_static_features(groups: list[str] | None = None) -> Path:
    """Run every (group, batch) and write data/interim/static_features.parquet."""
    import ee

    ee.Initialize(project=PROJECT)
    cells = cells_frame()
    n_batches = math.ceil(len(cells) / BATCH)
    for group in groups or list(GROUPS):
        for b in range(n_batches):
            t0 = time.time()
            fetch_batch(group, b, cells)
            log.info("%s batch %d/%d ok (%.0f s)", group, b + 1, n_batches, time.time() - t0)
    table = assemble(cells)
    out = data_dir("interim") / "static_features.parquet"
    table.to_parquet(out, index=False)
    return out
