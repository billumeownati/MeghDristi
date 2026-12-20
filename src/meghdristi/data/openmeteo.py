"""Archived ECMWF IFS forecasts at fixed lead times from the Open-Meteo Previous Runs API.

This is the real NWP baseline and the training input for the post-processing model (RQ3).
Free, no key, CC-BY 4.0, non-commercial use.

Archive facts (probed 2026-12-20): ECMWF IFS 0.25° starts on 2024-02-03; leads 1-7 are all available from
2024-02-10. Earlier months come back as all-NaN, so they are rejected rather than cached.

Quota: a request costs about n_variables * n_days * n_locations / 140 units (the API reports it in the
`x-ratelimit-cost` header) against 600 units per minute, roughly 5,000 per hour and 10,000 per day. One
location-month of 35 variables costs about 7.8 units, so ~1,300 location-months fit in a day. Locations are
therefore processed in farthest-point order (see locations.py): any prefix is a well-spread subset, and a
later run with more locations only fetches the missing ones.

Hourly data is requested in IST and aggregated to local calendar days here, because the Previous Runs API
has no daily aggregates and an IST day is what IMD observations use. `lead` d means the forecast issued d
days before the valid day.
"""

from __future__ import annotations

import logging
import time
from calendar import monthrange
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from meghdristi.config import data_dir
from meghdristi.data import catalog

log = logging.getLogger(__name__)

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs025"
ARCHIVE_START = "2024-02"  # first month with data; leads 1-7 complete from 2024-02-10
LEADS = tuple(range(1, 8))
HOURLY = {
    "temperature_2m": "t2m",
    "precipitation": "rain",
    "relative_humidity_2m": "rh",
    "wind_speed_10m": "wind",
    "pressure_msl": "mslp",
}
LICENCE = "CC-BY 4.0 Open-Meteo.com (ECMWF IFS open data); non-commercial use"
BATCH = 10  # locations per request
MIN_COVERAGE = 0.5  # a fetched month must have at least this share of non-NaN forecast values


class DailyLimitReached(RuntimeError):
    """Open-Meteo's daily quota is used up; finished months and locations are kept, rerun tomorrow."""


class EmptyMonth(RuntimeError):
    """The archive returned (almost) only NaN for this month."""


def _suffix(lead: int) -> str:
    return "" if lead == 0 else f"_previous_day{lead}"


def _param_names() -> list[str]:
    return [f"{var}{_suffix(d)}" for var in HOURLY for d in LEADS]


def hourly_to_daily(hourly: dict[str, list]) -> pd.DataFrame:
    """Aggregate one location's hourly payload to daily rows: date, lead, tmax, tmin, rain, rh, wind, mslp.

    A day is kept only if it has all 24 hours for that variable and lead, otherwise the value is NaN.
    """
    time_idx = pd.to_datetime(hourly["time"])
    date = time_idx.normalize()
    rows = []
    for lead in LEADS:
        cols: dict[str, pd.Series] = {}
        for var, short in HOURLY.items():
            s = pd.Series(hourly[f"{var}{_suffix(lead)}"], index=date, dtype="float64")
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


def _sleep_until(epoch: float, extra: float = 2.0) -> None:
    wait = max(0.0, epoch - time.time()) + extra
    log.info("rate limit: waiting %.0fs", wait)
    time.sleep(wait)


def _get(params: dict, retries: int = 5) -> list[dict]:
    for attempt in range(1, retries + 1):
        r = httpx.get(URL, params=params, timeout=120)
        if r.status_code == 429:
            reason = r.text[:200]
            log.warning("HTTP 429: %s", reason)
            lowered = reason.lower()
            if "daily" in lowered:
                raise DailyLimitReached(reason)
            # minutely: wait for the window to roll; hourly: wait most of an hour
            time.sleep(3700 if "hourly" in lowered else 65)
            continue
        if r.status_code >= 500:
            time.sleep(min(120, 5 * 2**attempt))
            continue
        r.raise_for_status()
        # Stay inside the per-minute window instead of provoking 429s.
        remaining = float(r.headers.get("x-ratelimit-remaining", "inf"))
        cost = float(r.headers.get("x-ratelimit-cost", "0"))
        if remaining < 1.5 * cost:
            _sleep_until(float(r.headers.get("x-ratelimit-reset", time.time() + 60)))
        data = r.json()
        return data if isinstance(data, list) else [data]
    raise RuntimeError("Open-Meteo kept failing; rerun later (finished months are kept)")


def _fetch_locations(locations: pd.DataFrame, year: int, month: int) -> pd.DataFrame:
    start = f"{year}-{month:02d}-01"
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
    return pd.concat(frames, ignore_index=True)


def fetch_month(locations: pd.DataFrame, year: int, month: int) -> Path:
    """Fetch one month for every location not already in the cached file, merge and cache it."""
    out = data_dir("raw") / "openmeteo" / "previous_runs" / f"{year}-{month:02d}.parquet"
    existing = pd.read_parquet(out) if out.exists() else None
    missing = locations
    if existing is not None:
        missing = locations[~locations["loc_id"].isin(existing["loc_id"].unique())]
        if missing.empty:
            return out
    new = _fetch_locations(missing, year, month)
    coverage = new[["tmax", "rain", "mslp"]].notna().to_numpy().mean()
    if coverage < MIN_COVERAGE:
        raise EmptyMonth(f"{year}-{month:02d}: only {coverage:.0%} of forecast values present")
    df = new if existing is None else pd.concat([existing, new], ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".parquet.part")
    df.to_parquet(tmp, index=False)
    tmp.replace(out)
    catalog.record(out, source_url=URL, licence=LICENCE, version=MODEL, note="IST daily aggregates of hourly")
    log.info("%d-%02d: +%d locations (%.0f%% coverage), %d rows total", year, month, len(missing),
             coverage * 100, len(df))
    return out


def last_full_month(today: pd.Timestamp | None = None) -> str:
    today = today or pd.Timestamp.now()
    return str(today.to_period("M") - 1)


def fetch_range(locations: pd.DataFrame, start: str, end: str) -> list[Path]:
    """Fetch every month from start to end (YYYY-MM), resumable and incremental in locations."""
    months = pd.period_range(max(pd.Period(start), pd.Period(ARCHIVE_START)), end, freq="M")
    return [fetch_month(locations, p.year, p.month) for p in months]
