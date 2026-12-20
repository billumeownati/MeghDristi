"""IMD gridded daily rainfall (0.25°) and temperature (1°) via imdlib.

Raw binary files go to data/raw/imd/<var>/<year>.grd (the IMD originals, never redistributed);
a per-year float32 NetCDF goes to data/interim/imd/<var>/<year>.nc. Both steps skip finished years.
"""

from __future__ import annotations

import logging
from pathlib import Path

from meghdrishti.config import data_dir
from meghdrishti.data import catalog

log = logging.getLogger(__name__)

VARS = ("rain", "tmax", "tmin")
SOURCE_URL = "https://imdpune.gov.in/Clim_Pred_LRF_New/Grided_Data_Download.html"
LICENCE = "IMD research use; do not redistribute raw files (publish derived products and code)"
VERSIONS = {
    "rain": "Pai et al. 2014, 0.25 deg",
    "tmax": "Srivastava et al. 2009, 1 deg",
    "tmin": "Srivastava et al. 2009, 1 deg",
}


def raw_file(var: str, year: int) -> Path | None:
    folder = data_dir("raw") / "imd" / var
    for candidate in (folder / f"{year}.grd", folder / f"{year}.GRD"):
        if candidate.exists():
            return candidate
    return None


def fetch_year(var: str, year: int) -> Path:
    """Download one year of one variable and convert it to NetCDF. Returns the NetCDF path."""
    import imdlib as imd

    if var not in VARS:
        raise ValueError(f"var must be one of {VARS}")
    out = data_dir("interim") / "imd" / var / f"{year}.nc"
    if out.exists():
        return out

    if raw_file(var, year) is None:
        imd.get_data(var, year, year, fn_format="yearwise", file_dir=str(data_dir("raw") / "imd"))
    raw = raw_file(var, year)
    if raw is None:
        raise FileNotFoundError(f"imdlib did not produce a raw file for {var} {year}")
    catalog.record(raw, source_url=SOURCE_URL, licence=LICENCE, version=VERSIONS[var])

    raw_dir = str(data_dir("raw") / "imd")
    ds = imd.open_data(var, year, year, fn_format="yearwise", file_dir=raw_dir).get_xarray().astype("float32")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".nc.part")
    ds.to_netcdf(tmp, encoding={v: {"zlib": True, "complevel": 4} for v in ds.data_vars})
    tmp.replace(out)
    return out


def fetch_range(var: str, start: int, end: int) -> list[Path]:
    paths = []
    for year in range(start, end + 1):
        try:
            paths.append(fetch_year(var, year))
            log.info("%s %d ok", var, year)
        except Exception as exc:  # keep going; failed years are reported at the end
            log.error("%s %d failed: %s", var, year, exc)
    expected = end - start + 1
    if len(paths) != expected:
        log.warning("%s: %d of %d years available; rerun to retry the rest", var, len(paths), expected)
    return paths
