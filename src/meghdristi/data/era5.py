"""ERA5 / ERA5-Land daily statistics from the Copernicus Climate Data Store (CDS).

Uses the `derived-era5-*-daily-statistics` datasets, so the CDS aggregates hourly data to *IST* days
(time_zone utc+05:30) for us. That matches IMD's observation day and avoids pulling 24x the data.

CDS rules that shape this module (learned 2026-12-20):
- Requests must be sent one at a time per dataset: a second queued request is rejected with
  "Maximum number queued requests for this dataset has been reached". Work is therefore sequential, with the
  single-levels and ERA5-Land datasets allowed to run side by side in separate processes.
- Queue time dominates, so one request covers a whole year (fewer, bigger requests), splitting into months
  only if CDS says the request is too large.
- Files are cached per (group, year); finished files are never requested again.
"""

from __future__ import annotations

import logging
import shutil
import time
import zipfile
from calendar import monthrange
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import xarray as xr

from meghdristi.config import data_dir, load_config
from meghdristi.data import catalog

log = logging.getLogger(__name__)

SINGLE = "derived-era5-single-levels-daily-statistics"
LAND = "derived-era5-land-daily-statistics"
LICENCE = (
    "Copernicus ERA5, CC-BY 4.0 (Hersbach et al. 2020); "
    "contains modified Copernicus Climate Change Service information"
)
LAG_DAYS = 10  # ERA5T is complete about 5 days behind real time; keep a margin


@dataclass(frozen=True)
class Group:
    name: str
    dataset: str
    statistic: str
    variables: tuple[str, ...]
    region: str  # key in configs/regions.yaml


GROUPS: dict[str, Group] = {
    g.name: g
    for g in (
        Group(
            "mean",
            SINGLE,
            "daily_mean",
            (
                "2m_temperature",
                "2m_dewpoint_temperature",
                "10m_u_component_of_wind",
                "10m_v_component_of_wind",
                "mean_sea_level_pressure",
                "surface_pressure",
                "total_column_water_vapour",
                "volumetric_soil_water_layer_1",
            ),
            "india",
        ),
        Group(
            "max",
            SINGLE,
            "daily_maximum",
            ("2m_temperature", "convective_available_potential_energy"),
            "india",
        ),
        Group("min", SINGLE, "daily_minimum", ("2m_temperature",), "india"),
        Group("sum", SINGLE, "daily_sum", ("total_precipitation",), "india"),
        Group("land_max", LAND, "daily_maximum", ("2m_temperature",), "deep_dive"),
        Group("land_min", LAND, "daily_minimum", ("2m_temperature",), "deep_dive"),
    )
}


def area_for(region: str) -> list[float]:
    """CDS area order: [north, west, south, east]."""
    w, s, e, n = load_config("regions")[region]["bbox"]
    return [n, w, s, e]


def available_months(year: int, today: pd.Timestamp | None = None) -> list[int]:
    """Months of `year` whose last day is at least LAG_DAYS in the past."""
    today = today or pd.Timestamp.now().normalize()
    cutoff = today - pd.Timedelta(days=LAG_DAYS)
    return [m for m in range(1, 13) if pd.Timestamp(year, m, monthrange(year, m)[1]) <= cutoff]


def build_request(group: Group, year: int, months: list[int]) -> dict:
    """The CDS request body for one group, year and set of months."""
    req = {
        "variable": list(group.variables),
        "year": str(year),
        "month": [f"{m:02d}" for m in months],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "daily_statistic": group.statistic,
        "time_zone": "utc+05:30",
        "frequency": "1_hourly",
        "area": area_for(group.region),
    }
    if group.dataset == SINGLE:
        req["product_type"] = "reanalysis"
    return req


def expected_days(year: int, months: list[int]) -> int:
    return sum(monthrange(year, m)[1] for m in months)


def out_path(group: Group, year: int, month: int | None = None) -> Path:
    name = f"{year}.nc" if month is None else f"{year}-{month:02d}.nc"
    return data_dir("raw") / "era5" / group.name / name


def normalize_download(path: Path) -> None:
    """CDS may return a zip of several NetCDF files; merge it into one NetCDF in place."""
    if not zipfile.is_zipfile(path):
        return
    tmp_dir = path.with_suffix(".unzipped")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp_dir)
    parts = sorted(tmp_dir.glob("*.nc"))
    if not parts:
        raise ValueError(f"zip from CDS contained no NetCDF files: {path}")
    datasets = [xr.open_dataset(p).load() for p in parts]
    merged = xr.merge(datasets)
    for ds in datasets:
        ds.close()
    path.unlink()
    merged.to_netcdf(path)
    shutil.rmtree(tmp_dir, ignore_errors=True)


def validate(path: Path, group: Group, n_days: int) -> None:
    """Raise if the file does not hold n_days of data for every requested variable."""
    with xr.open_dataset(path) as ds:
        tdim = "valid_time" if "valid_time" in ds.dims else "time"
        if ds.sizes[tdim] != n_days:
            raise ValueError(f"{path.name}: {ds.sizes[tdim]} days, expected {n_days}")
        if len(ds.data_vars) < len(group.variables):
            raise ValueError(f"{path.name}: {len(ds.data_vars)} variables, expected {len(group.variables)}")
        for name, var in ds.data_vars.items():
            if bool(var.isnull().all()):
                raise ValueError(f"{path.name}: variable {name} is all NaN")


BAD_STATES = {"failed", "rejected", "dismissed", "deleted"}


def make_client():
    """Datastores client using the key in ~/.cdsapirc (the key is never logged or printed)."""
    import os

    from cdsapi.api import read_config
    from ecmwf.datastores import Client

    cfg = read_config(os.path.expanduser("~/.cdsapirc"))
    return Client(url=cfg["url"], key=cfg["key"], progress=False)


def _reattach(client, jobfile: Path):
    """The CDS job recorded in `jobfile`, if it still exists and has not failed; else None (file removed)."""
    if not jobfile.exists():
        return None
    try:
        remote = client.get_remote(jobfile.read_text(encoding="utf-8").strip())
        if remote.status not in BAD_STATES:
            log.info("reattached to CDS job %s (%s)", remote.request_id, remote.status)
            return remote
    except Exception as exc:  # job expired or unknown to the server
        log.warning("could not reattach to the saved CDS job: %s", str(exc)[:120])
    jobfile.unlink(missing_ok=True)
    return None


def _submit(client, group: Group, req: dict):
    """Submit one job, waiting patiently while CDS says our dataset queue is full."""
    for attempt in range(1, 8):
        try:
            return client.submit(group.dataset, req)
        except Exception as exc:
            if "queued requests" in str(exc):
                log.warning("CDS queue full, waiting 120 s (%d/7)", attempt)
                time.sleep(120)
                continue
            raise
    raise RuntimeError("CDS queue stayed full; rerun later")


def _retrieve(client, group: Group, req: dict, target: Path) -> None:
    """Run one CDS job to completion and download it to `target`.

    The job id is saved next to the target, so after a restart (or a PC shutdown) the same job is picked up again
    instead of a new one joining the back of the queue.
    """
    jobfile = target.with_suffix(".job")
    remote = _reattach(client, jobfile)
    if remote is None:
        remote = _submit(client, group, req)
        jobfile.write_text(remote.request_id, encoding="utf-8")
        log.info("submitted CDS job %s", remote.request_id)
    try:
        remote.download(str(target))
    except Exception:
        try:
            if remote.status in BAD_STATES:
                jobfile.unlink(missing_ok=True)
        except Exception:
            pass
        raise
    jobfile.unlink(missing_ok=True)


def _is_too_large(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "too large" in msg or "cost limits" in msg or "request is too large" in msg


def fetch_file(client, group: Group, year: int, months: list[int], month: int | None) -> Path:
    """Fetch one cache file (a whole year, or one month) and catalog it."""
    final = out_path(group, year, month)
    if final.exists():
        return final
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_suffix(".nc.part")
    use = [month] if month else months
    _retrieve(client, group, build_request(group, year, use), part)
    normalize_download(part)
    validate(part, group, expected_days(year, use))
    part.replace(final)
    catalog.record(final, source_url=f"cds:{group.dataset}", licence=LICENCE, version="ERA5",
                   note=f"{group.statistic} IST days; vars: {', '.join(group.variables)}")
    return final


def fetch_year(client, group: Group, year: int) -> list[Path]:
    """All files for one year: a single yearly file when the year is complete, else per month."""
    months = available_months(year)
    if not months:
        return []
    complete_year = len(months) == 12
    if complete_year:
        if out_path(group, year).exists():
            return [out_path(group, year)]
        month_files = [out_path(group, year, m) for m in months]
        if all(p.exists() for p in month_files):
            return month_files
        try:
            return [fetch_file(client, group, year, months, None)]
        except Exception as exc:
            if not _is_too_large(exc):
                raise
            log.warning("%s %d too large for one request, splitting by month", group.name, year)
    return [fetch_file(client, group, year, months, m) for m in months]


def fetch_range(group_name: str, start: int, end: int) -> list[Path]:
    """Sequentially fetch every year of a group. Resumable; logs and continues past failed years."""
    group = GROUPS[group_name]
    client = make_client()
    paths: list[Path] = []
    for year in range(start, end + 1):
        t0 = time.time()
        try:
            got = fetch_year(client, group, year)
        except Exception as exc:
            log.error("%s %d failed: %s", group.name, year, str(exc)[:300])
            continue
        paths += got
        log.info("%s %d ok (%d file(s), %.0f s)", group.name, year, len(got), time.time() - t0)
    return paths
