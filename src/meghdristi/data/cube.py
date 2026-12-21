"""Zarr cubes on the IMD 0.25 degree grid: `data/interim/cube/{imd,era5,era5land}.zarr`.

Every cube has dims (time, lat, lon), a continuous daily calendar (days a source lacks are NaN, never filled), float32
data and a `cell_id` layer that links grid points to the `cells` table (-1 = not a land cell). Cubes are rebuilt
from scratch each run (idempotent); a full IMD rebuild takes a few minutes.

* imd.zarr      rain (0.25 native), tmax and tmin (1 degree native, assigned to the cell that contains each centre)
* era5.zarr     ERA5 daily statistics selected onto the IMD nodes (no interpolation), in IST days
* era5land.zarr ERA5-Land tmax/tmin, conservatively averaged from 0.1 to 0.25 degrees (deep-dive box only)

Timing caveat: IMD rain is a 24 h total ending 08:30 IST, while ERA5 daily statistics here are 00:00-24:00 IST
days, so rain differs by an 8.5 h phase that daily files cannot remove. Compare rain on multi-day totals, or fetch
hourly ERA5 if exact alignment is needed.
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from meghdristi.config import data_dir, load_config
from meghdristi.data import regrid
from meghdristi.data.grid import land_cells

log = logging.getLogger(__name__)

CHUNK_SPACE = (43, 45)  # about 3 x 3 spatial tiles on the full India grid
CHUNK_TIME = 365
LAND_YEAR = 2023  # the year whose rain mask defines the cells table (web/data/cells.json)

# output name -> (ERA5 group, variable in the file); transforms are in `_era5_year`.
ERA5_SOURCES = {
    "tmax": ("max", "t2m"),
    "tmin": ("min", "t2m"),
    "t2m_mean": ("mean", "t2m"),
    "d2m_mean": ("mean", "d2m"),
    "u10": ("mean", "u10"),
    "v10": ("mean", "v10"),
    "mslp": ("mean", "msl"),
    "sp": ("mean", "sp"),
    "tcwv": ("mean", "tcwv"),
    "swvl1": ("mean", "swvl1"),
    "cape_max": ("max", "cape"),
    "rain": ("sum", "tp"),
}
# Plausible physical range per output variable; counts outside are reported, never removed.
ERA5_RANGES = {
    "tmax": (-60, 60), "tmin": (-70, 50), "t2m_mean": (-65, 55), "d2m_mean": (-80, 40), "rh": (0, 100),
    "wind_vecmean": (0, 60), "mslp": (850, 1100), "sp": (300, 1100), "tcwv": (0, 120), "swvl1": (0, 1),
    "cape_max": (0, 10000), "rain": (0, 1500),
}  # fmt: skip
IMD_META = {
    "rain": {"units": "mm/day", "native_resolution": 0.25},
    "tmax": {"units": "degC", "native_resolution": 1.0},
    "tmin": {"units": "degC", "native_resolution": 1.0},
}
LAND_SOURCES = {"tmax_land": "land_max", "tmin_land": "land_min"}


def cube_dir() -> Path:
    path = data_dir("interim") / "cube"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cube_path(name: str) -> Path:
    return cube_dir() / f"{name}.zarr"


def open_cube(name: str) -> xr.Dataset:
    """Open a cube lazily (no dask needed); `.load()` or `.values` reads what you ask for."""
    return xr.open_zarr(cube_path(name), chunks=None, consolidated=False)


# --- shared helpers ----------------------------------------------------------------------------------------------


def calendar_year(year: int) -> pd.DatetimeIndex:
    return pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")


def cell_id_grid() -> xr.DataArray:
    """int32 (lat, lon): the cells-table id of each land cell (rain mask of LAND_YEAR), -1 elsewhere."""
    lat, lon = regrid.imd_axes()
    with xr.open_dataset(data_dir("interim") / "imd" / "rain" / f"{LAND_YEAR}.nc") as ds:
        cells = land_cells(ds["rain"].load())
    out = np.full((lat.size, lon.size), -1, dtype="int32")
    iy = np.rint((cells[:, 0] - lat[0]) / regrid.IMD_STEP).astype(int)
    ix = np.rint((cells[:, 1] - lon[0]) / regrid.IMD_STEP).astype(int)
    out[iy, ix] = np.arange(len(cells), dtype="int32")
    return xr.DataArray(out, dims=("lat", "lon"), coords={"lat": lat, "lon": lon}, name="cell_id")


def _encoding(ds: xr.Dataset) -> dict:
    from zarr.codecs import BloscCodec

    comp = BloscCodec(cname="zstd", clevel=5, shuffle="bitshuffle")
    enc: dict = {"time": {"units": "days since 1900-01-01", "dtype": "int32"}}
    for name, var in ds.data_vars.items():
        if "time" in var.dims:
            chunks = (
                min(CHUNK_TIME, ds.sizes["time"]),
                min(CHUNK_SPACE[0], ds.sizes["lat"]),
                min(CHUNK_SPACE[1], ds.sizes["lon"]),
            )
            enc[name] = {"chunks": chunks, "compressors": [comp]}
        else:
            enc[name] = {"compressors": [comp]}
    return enc


def write_cube(name: str, years: Iterator[xr.Dataset], attrs: dict, static: xr.Dataset | None = None) -> Path:
    """Write one dataset per year to <name>.zarr, replacing any existing store. Returns the store path."""
    path = cube_path(name)
    shutil.rmtree(path, ignore_errors=True)
    first = True
    for ds in years:
        ds = ds.drop_encoding()
        ds.attrs.update(attrs)  # appends rewrite the group attributes, so every year carries them
        if first:
            if static is not None:
                ds = ds.assign({k: v for k, v in static.data_vars.items()})
            ds.to_zarr(path, mode="w", encoding=_encoding(ds), consolidated=False)
            first = False
        else:
            ds.to_zarr(path, mode="a", append_dim="time", consolidated=False)
    if first:
        raise ValueError(f"no data to write for cube {name!r}")
    return path


# --- IMD cube ----------------------------------------------------------------------------------------------------


def _imd_year(year: int, lat: np.ndarray, lon: np.ndarray) -> xr.Dataset:
    days = calendar_year(year)
    out: dict[str, xr.DataArray] = {}
    for var in ("rain", "tmax", "tmin"):
        with xr.open_dataset(data_dir("interim") / "imd" / var / f"{year}.nc") as ds:
            da = ds[var].load()
        da = da.reindex(time=days)
        if var == "rain":
            da = regrid.select_nodes(da, "lat", "lon", lat, lon)
        else:
            da = regrid.block_assign(da, "lat", "lon", 1.0, lat, lon)
        out[var] = da.astype("float32").transpose("time", "lat", "lon")
    return xr.Dataset(out)


def build_imd_cube(years: tuple[int, int] | None = None) -> dict:
    """Build imd.zarr. Returns a small report: years, days with no data, rain outside the land mask."""
    lat, lon = regrid.imd_axes()
    first, last = years or tuple(load_config("periods")["stats_period"])
    cell_id = cell_id_grid()
    report = {"rain_outside_mask": 0, "empty_days": {"rain": 0, "tmax": 0, "tmin": 0}}
    mask = (cell_id >= 0).values

    def gen() -> Iterator[xr.Dataset]:
        for year in range(first, last + 1):
            ds = _imd_year(year, lat, lon)
            for var, meta in IMD_META.items():
                ds[var].attrs.update(meta)
            report["rain_outside_mask"] += int(np.isfinite(ds["rain"].values[:, ~mask]).sum())
            for var in report["empty_days"]:
                report["empty_days"][var] += int((~np.isfinite(ds[var].values).any(axis=(1, 2))).sum())
            yield ds

    attrs = {
        "title": "MeghDristi IMD cube on the IMD 0.25 degree grid",
        "source": "IMD gridded rainfall (0.25 deg) and temperature (1 deg), via imdlib",
        "tmax_tmin_note": "native 1 degree; each cell takes the 1 degree cell containing its centre (not interpolated)",
        "rain_day": "24 h total ending 08:30 IST, dated by the end day",
    }
    path = write_cube("imd", gen(), attrs, static=cell_id.to_dataset())
    return {"path": str(path), "years": (first, last), **report}


# --- ERA5 cube ---------------------------------------------------------------------------------------------------


def _era5_files(group: str, year: int) -> list[Path]:
    base = data_dir("raw") / "era5" / group
    whole = base / f"{year}.nc"
    return [whole] if whole.exists() else sorted(base.glob(f"{year}-??.nc"))


def era5_years_available(groups: set[str] | None = None) -> list[int]:
    groups = groups or {g for g, _ in ERA5_SOURCES.values()}
    years: set[int] = set()
    for g in groups:
        for p in (data_dir("raw") / "era5" / g).glob("*.nc"):
            years.add(int(p.stem[:4]))
    return sorted(years)


def standardize(ds: xr.Dataset) -> xr.Dataset:
    """ERA5 NetCDF to dims (time, lat, lon) with a plain daily time axis and no auxiliary coordinates."""
    names = {"valid_time": "time", "latitude": "lat", "longitude": "lon"}
    ds = ds.rename({k: v for k, v in names.items() if k in ds.dims})
    if "expver" in ds.dims:  # ERA5T and final ERA5 stored side by side: take whichever is filled
        ds = ds.max("expver")
    ds = ds.drop_vars([v for v in ("number", "expver") if v in ds.coords])
    return ds.assign_coords(time=pd.DatetimeIndex(ds["time"].values).normalize())


def _open_group_year(group: str, year: int) -> xr.Dataset | None:
    files = _era5_files(group, year)
    if not files:
        return None
    parts = []
    for f in files:
        with xr.open_dataset(f) as raw:
            parts.append(standardize(raw.load()))
    return xr.concat(parts, dim="time") if len(parts) > 1 else parts[0]


def _era5_year(year: int, lat: np.ndarray, lon: np.ndarray, report: dict) -> xr.Dataset | None:
    days = calendar_year(year)
    opened: dict[str, xr.Dataset | None] = {}

    def get(group: str, var: str) -> xr.DataArray | None:
        if group not in opened:
            opened[group] = _open_group_year(group, year)
        ds = opened[group]
        if ds is None:
            return None
        if var not in ds:
            raise KeyError(f"ERA5 {group}/{year}: variable {var!r} not in file (has {list(ds.data_vars)})")
        da = regrid.select_nodes(ds[var], "lat", "lon", lat, lon)
        return da.reindex(time=days).astype("float32")

    def nan() -> xr.DataArray:
        return xr.DataArray(
            np.full((days.size, lat.size, lon.size), np.nan, dtype="float32"),
            dims=("time", "lat", "lon"),
            coords={"time": days, "lat": lat, "lon": lon},
        )

    raw = {name: get(group, var) for name, (group, var) in ERA5_SOURCES.items()}
    if all(v is None for v in raw.values()):
        return None
    out: dict[str, xr.DataArray] = {}
    for name, da in raw.items():
        da = nan() if da is None else da
        if name in ("tmax", "tmin", "t2m_mean", "d2m_mean"):
            da = regrid.kelvin_to_celsius(da)
        elif name in ("mslp", "sp"):
            da = da / 100.0  # Pa to hPa
        elif name == "rain":
            da = da * 1000.0  # m to mm
        out[name] = da.astype("float32")
    out["rh"] = regrid.relative_humidity(out["t2m_mean"], out["d2m_mean"]).astype("float32")
    out["wind_vecmean"] = np.hypot(out["u10"], out["v10"]).astype("float32")
    ds = xr.Dataset({k: v.transpose("time", "lat", "lon") for k, v in out.items()})
    for name, (lo, hi) in ERA5_RANGES.items():
        v = ds[name].values
        report["out_of_range"][name] = report["out_of_range"].get(name, 0) + int(np.nansum((v < lo) | (v > hi)))
        report["valid_days"][name] = report["valid_days"].get(name, 0) + int(np.isfinite(v).any(axis=(1, 2)).sum())
    report["total_days"] += days.size
    return ds


def build_era5_cube() -> dict:
    """Build era5.zarr from every ERA5 year on disk (years in between that are missing stay NaN)."""
    years = era5_years_available()
    if not years:
        raise FileNotFoundError("no ERA5 files under data/raw/era5/")
    lat, lon = regrid.imd_axes()
    cell_id = cell_id_grid()
    report: dict = {"out_of_range": {}, "valid_days": {}, "total_days": 0}

    def gen() -> Iterator[xr.Dataset]:
        for year in range(years[0], years[-1] + 1):
            ds = _era5_year(year, lat, lon, report)
            if ds is None:  # a gap between years: keep the calendar continuous
                ds = xr.Dataset({k: xr.full_like(v, np.nan) for k, v in _template(year, lat, lon).items()})
                report["total_days"] += calendar_year(year).size
            yield ds

    attrs = {
        "title": "MeghDristi ERA5 cube on the IMD 0.25 degree grid",
        "source": "ERA5 daily statistics, IST days (CDS derived-era5-single-levels-daily-statistics)",
        "licence": "Copernicus ERA5, CC-BY 4.0; contains modified Copernicus Climate Change Service information",
        "rh_note": "from daily-mean temperature and dew point (not the mean of hourly RH)",
        "wind_vecmean_note": "speed of the daily-mean wind vector; underestimates the mean of hourly speeds",
        "rain_note": "00-24 IST total; IMD rain is 08:30-08:30 IST",
    }
    path = write_cube("era5", gen(), attrs, static=cell_id.to_dataset())
    return {"path": str(path), "years": (years[0], years[-1]), **report}


def _template(year: int, lat: np.ndarray, lon: np.ndarray) -> dict[str, xr.DataArray]:
    days = calendar_year(year)
    base = xr.DataArray(
        np.full((days.size, lat.size, lon.size), np.nan, dtype="float32"),
        dims=("time", "lat", "lon"),
        coords={"time": days, "lat": lat, "lon": lon},
    )
    return {name: base for name in [*ERA5_SOURCES, "rh", "wind_vecmean"]}


# --- ERA5-Land cube ----------------------------------------------------------------------------------------------


def build_era5land_cube() -> dict:
    """Build era5land.zarr: ERA5-Land tmax/tmin averaged conservatively onto the deep-dive part of the IMD grid."""
    box = tuple(load_config("regions")["deep_dive"]["bbox"])
    lat, lon = regrid.subgrid(box)  # type: ignore[arg-type]
    base = data_dir("raw") / "era5"
    years = sorted({int(p.stem[:4]) for g in LAND_SOURCES.values() for p in (base / g).glob("*.nc")})
    if not years:
        raise FileNotFoundError("no ERA5-Land files under data/raw/era5/land_max or land_min")
    report = {"cover_min": 0.5}

    def gen() -> Iterator[xr.Dataset]:
        for year in range(years[0], years[-1] + 1):
            days = calendar_year(year)
            out = {}
            for name, group in LAND_SOURCES.items():
                ds = _open_group_year(group, year)
                if ds is None:
                    arr = np.full((days.size, lat.size, lon.size), np.nan, dtype="float32")
                    coords = {"time": days, "lat": lat, "lon": lon}
                    out[name] = xr.DataArray(arr, dims=("time", "lat", "lon"), coords=coords)
                    continue
                da = ds["t2m"].reindex(time=days)
                da = regrid.conservative(da, "lat", "lon", 0.1, lat, lon, min_cover=report["cover_min"])
                out[name] = regrid.kelvin_to_celsius(da).transpose("time", "lat", "lon").astype("float32")
            yield xr.Dataset(out)

    attrs = {
        "title": "MeghDristi ERA5-Land tmax/tmin on the IMD 0.25 degree grid (deep-dive box)",
        "source": "ERA5-Land daily statistics, IST days; 0.1 degree averaged with exact overlap weights",
        "min_cover": "a cell needs at least 50 percent of its area covered by valid land cells",
    }
    path = write_cube("era5land", gen(), attrs)
    return {"path": str(path), "years": (years[0], years[-1]), **report}


BUILDERS: dict[str, Callable[[], dict]] = {
    "imd": build_imd_cube,
    "era5": build_era5_cube,
    "era5land": build_era5land_cube,
}
