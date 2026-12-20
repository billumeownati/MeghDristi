"""Archived ECMWF IFS forecasts at fixed lead times from the Open-Meteo Previous Runs API.

This is the real NWP baseline and the training input for the post-processing model (RQ3).
Free, no key, CC-BY 4.0, non-commercial use. Archive starts Jan 2024.

Hourly data is requested in IST and aggregated to local calendar days here, because the Previous Runs API
has no daily aggregates and an IST day is what IMD observations use. `lead` d means the forecast issued d
days before the valid day (d = 0 is the latest run available for that day).
"""

from __future__ import annotations

import logging
import time
from calendar import monthrange
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from meghdrishti.config import data_dir
from meghdrishti.data import catalog

log = logging.getLogger(__name__)

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs025"
LEADS = tuple(range(0, 8))
HOURLY = {
    "temperature_2m": "t2m",
    "precipitation": "rain",
    "relative_humidity_2m": "rh",
    "wind_speed_10m": "wind",
    "pressure_msl": "mslp",
}
LICENCE = "CC-BY 4.0 Open-Meteo.com (ECMWF IFS open data); non-commercial use"
BATCH = 10  # locations per request


def _param_names() -> list[str]:
    names = []
    for var in HOURLY:
        names.append(var)
        names.extend(f"{var}_previous_day{d}" for d in LEADS if d > 0)
    return names


def hourly_to_daily(hourly: dict[str, list]) -> pd.DataFrame:
    """Aggregate one location's hourly payload to daily rows: date, lead, tmax, tmin, rain, rh, wind, mslp.

    A day is kept only if it has all 24 hours for that variable and lead, otherwise the value is NaN.
    """
    time_idx = pd.to_datetime(hourly["time"])
    date = time_idx.normalize()
    rows = []
    for lead in LEADS:
        suffix = "" if lead == 0 else f"_previous_day{lead}"
        cols: dict[str, pd.Series] = {}
        for var, short in HOURLY.items():
            s = pd.Series(hourly[f"{var}{suffix}"], index=date, dtype="float64")
            g = s.groupby(level=0)
            complete = g.count() == 24
            if short == "t2m":
                cols["tmax"] = g.max().where(complete)
                cols["tmin"] = g.min().where(complete)
            elif short == "rain":
                cols["rain"] = g.sum(min_count=24)
            else:
                cols[short] = g.mean().where(complete)
        day = pd.DataFrame(cols)
        day.insert(0, "lead", lead)
        rows.append(day.rename_axis("date").reset_index())
    return pd.concat(rows, ignore_index=True)


def _get(params: dict, retries: int = 6) -> list[dict]:
    for attempt in range(1, retries + 1):
        r = httpx.get(URL, params=params, timeout=120)
        if r.status_code == 429 or r.status_code >= 500:
            wait = min(120, 5 * 2**attempt)
            log.warning("HTTP %d, waiting %ds (%d/%d)", r.status_code, wait, attempt, retries)
            time.sleep(wait)
            continue
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else [data]
    raise RuntimeError("Open-Meteo kept rate-limiting; rerun later (finished months are kept)")


def fetch_month(locations: pd.DataFrame, year: int, month: int) -> Path:
    """Fetch and cache one month for every location. Returns the parquet path; skips if it exists."""
    out = data_dir("raw") / "openmeteo" / "previous_runs" / f"{year}-{month:02d}.parquet"
    if out.exists():
        have = set(pd.read_parquet(out, columns=["loc_id"])["loc_id"].unique())
        if set(locations["loc_id"]) <= have:
            return out
        log.info("%d-%02d: cached file lacks some locations, refetching", year, month)
    start =f"{year}-{month:02d}-01"
    end = f"{year}-{month:02d}-{monthrange(year, month)[1]:02d}"
    frames = []
    for i in range(0, len(locations), BATCH):
        chunk = locations.iloc[i : i + BATCH]
        params = {
            "latitude": ",".join(f"{v:.2f}" for v in chunk["lat"]),
            "longitude": ",".join(f"{v:.2f}" for v in chunk["lon"]),
            "hourly": ",".join(_param_names()),
            "models": MODEL,
            "start_date": start,
            "end_date": end,
            "timezone": "Asia/Kolkata",
        }
        for loc_id, payload in zip(chunk["loc_id"], _get(params), strict=True):
            daily = hourly_to_daily(payload["hourly"])
            daily.insert(0, "loc_id", int(loc_id))
            daily["elev_m"] = payload.get("elevation", np.nan)
            frames.append(daily)
        time.sleep(1.0)  # stay well inside the free-tier rate limit
    df = pd.concat(frames, ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".parquet.part")
    df.to_parquet(tmp, index=False)
    tmp.replace(out)
    catalog.record(out, source_url=URL, licence=LICENCE, version=MODEL, note="IST daily aggregates of hourly")
    log.info("%d-%02d: %d rows", year, month, len(df))
    return out


def fetch_range(locations: pd.DataFrame, start: str, end: str) -> list[Path]:
    """Fetch every month from start to end (YYYY-MM), resumable."""
    months = pd.period_range(start, end, freq="M")
    return [fetch_month(locations, p.year, p.month) for p in months]
