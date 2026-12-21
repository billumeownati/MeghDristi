"""Today's ECMWF IFS 0.25 degree forecast at every grid cell, from Open-Meteo's forecast endpoint.

The same model and the same hourly-to-daily rules as the training archive (`openmeteo.hourly_to_daily`): a day is
kept only when it has all 24 hours; Tmax/Tmin are the day's max/min of hourly 2 m temperature, rain is the sum,
the rest are means; days are Indian Standard Time days. Units are Open-Meteo's defaults (wind in km/h), the same as
in training; `to_display` converts for the website.

Open-Meteo bills one call per location, allows 600 calls a minute and 10,000 a day on the free tier, so a run over
~5,000 cells takes about ten minutes and uses half the daily quota.
"""

from __future__ import annotations

import logging
import time

import httpx
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs025"
HOURLY = "temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m,pressure_msl"
FORECAST_DAYS = 8  # today plus leads 1-7
BATCH = 100  # locations per request
VARIABLES = ("tmax", "tmin", "rain", "rh", "wind", "mslp")


class DailyLimitReached(RuntimeError):
    """The free daily quota is used up; nothing was published."""


def to_display(variable: str, values: np.ndarray) -> np.ndarray:
    """Website units: wind in m/s (Open-Meteo gives km/h); the rest are unchanged."""
    return values / 3.6 if variable == "wind" else values


def _get(params: dict, next_cost: float, retries: int = 6) -> list[dict]:
    """One request; afterwards waits for the rate-limit window to reset only if the next request would not fit in it."""
    for attempt in range(1, retries + 1):
        try:
            r = httpx.get(URL, params=params, timeout=120)
        except httpx.TransportError as exc:  # connect/read timeouts and resets happen now and then on shared runners
            log.warning("network error (attempt %d/%d): %s", attempt, retries, exc)
            time.sleep(min(120, 5 * 2**attempt))
            continue
        if r.status_code == 429:
            text = r.text[:200].lower()
            log.warning("HTTP 429: %s", text)
            if "daily" in text:
                raise DailyLimitReached(text)
            time.sleep(3700 if "hourly" in text else 65)
            continue
        if r.status_code >= 500:
            time.sleep(min(120, 5 * 2**attempt))
            continue
        r.raise_for_status()
        remaining = float(r.headers.get("x-ratelimit-remaining", "inf"))
        if remaining < next_cost:
            reset = float(r.headers.get("x-ratelimit-reset", time.time() + 60))
            time.sleep(max(0.0, reset - time.time()) + 2.0)
        data = r.json()
        return data if isinstance(data, list) else [data]
    raise RuntimeError("Open-Meteo kept failing; nothing was published")


def hourly_to_days(hourly: dict[str, list]) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray]]:
    """One location's hourly payload to (dates, {variable: (days,) array}); incomplete days are NaN."""
    t = pd.to_datetime(hourly["time"])
    day = t.normalize()
    dates = pd.DatetimeIndex(day.unique())

    def per_day(name: str, how: str) -> np.ndarray:
        s = pd.Series(pd.to_numeric(pd.Series(hourly[name]), errors="coerce").to_numpy(), index=day)
        g = s.groupby(level=0)
        value = {"max": g.max, "min": g.min, "sum": lambda: g.sum(min_count=24), "mean": g.mean}[how]()
        return value.where(g.count() == 24).reindex(dates).to_numpy(dtype=float)

    return dates, {
        "tmax": per_day("temperature_2m", "max"),
        "tmin": per_day("temperature_2m", "min"),
        "rain": per_day("precipitation", "sum"),
        "rh": per_day("relative_humidity_2m", "mean"),
        "wind": per_day("wind_speed_10m", "mean"),
        "mslp": per_day("pressure_msl", "mean"),
    }


def fetch_forecast(lat: np.ndarray, lon: np.ndarray) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray]]:
    """Daily ECMWF values for every location: (dates, {variable: (locations, days)}). Day 0 is today (IST)."""
    out: dict[str, np.ndarray] | None = None
    dates: pd.DatetimeIndex | None = None
    for i in range(0, len(lat), BATCH):
        params = {
            "latitude": ",".join(f"{v:.2f}" for v in lat[i : i + BATCH]),
            "longitude": ",".join(f"{v:.2f}" for v in lon[i : i + BATCH]),
            "hourly": HOURLY,
            "models": MODEL,
            "forecast_days": FORECAST_DAYS,
            "timezone": "Asia/Kolkata",
        }
        next_cost = float(min(BATCH, max(len(lat) - i - BATCH, 0)))
        payloads = _get(params, next_cost)
        if len(payloads) != len(lat[i : i + BATCH]):
            raise RuntimeError(f"asked for {len(lat[i : i + BATCH])} locations, got {len(payloads)}")
        for j, payload in enumerate(payloads):
            d, vals = hourly_to_days(payload["hourly"])
            if out is None:
                dates = d
                out = {v: np.full((len(lat), len(d)), np.nan) for v in VARIABLES}
            elif not d.equals(dates):
                raise RuntimeError("locations returned different dates")
            for v in VARIABLES:
                out[v][i + j] = vals[v]
        log.info("fetched %d / %d locations", min(i + BATCH, len(lat)), len(lat))
    assert out is not None and dates is not None
    return dates, out
