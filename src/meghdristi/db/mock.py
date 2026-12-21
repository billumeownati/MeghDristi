"""Placeholder forecasts so the website can run on the real database before any model exists.

The fields are a Python port of `web/lib/mock.ts` (same formulas, same Int16 rounding), so the site looks the same
whether it reads the database or the built-in generator. Everything produced here is flagged `is_mock` and must
never be presented as a real forecast.
"""

from __future__ import annotations

import numpy as np

MOCK_ISSUE = "2000-01-01T00:00:00+00:00"
MOCK_MODEL_VERSION = "mock-0"
VARIABLES = ("tmax", "tmin", "rain", "rh", "wind", "mslp")
LEADS = tuple(range(1, 8))
PRODUCTS = ("ml_p10", "ml_p50", "ml_p90", "ecmwf_raw")
# Int16 packing: raw = round(value / scale). Same as web/lib/variables.ts.
SCALES = {"tmax": 0.01, "tmin": 0.01, "rain": 0.1, "rh": 0.1, "wind": 0.01, "mslp": 0.1}
MISSING = -32768


def field(variable: str, lat: np.ndarray, lon: np.ndarray, lead: int) -> np.ndarray:
    """The median mock field in physical units."""
    drift = lead * 0.3
    if variable == "tmax":
        return 44 - 0.6 * (lat - 10) + 2.5 * np.sin(0.35 * lon + drift) + 1.5 * np.cos(0.5 * lat)
    if variable == "tmin":
        return 33 - 0.8 * (lat - 8) + 1.5 * np.sin(0.3 * lon + drift)
    if variable == "rain":
        w = np.sin(0.5 * lat + 0.2 * lead) * np.cos(0.4 * lon - 0.1 * lead)
        return np.maximum(0, w) ** 2 * 90 * np.where(lat < 24, 1.0, 0.5)
    if variable == "rh":
        return 55 + 30 * np.cos(0.25 * lat + 0.2 * lon + 0.15 * lead)
    if variable == "wind":
        return 3 + 4 * np.abs(np.sin(0.3 * lat + 0.2 * lon + drift))
    if variable == "mslp":
        return 1008 + 6 * np.sin(0.2 * lat + 0.3 * lon + 0.2 * lead)
    raise ValueError(f"unknown variable: {variable}")


def _band(variable: str, median: np.ndarray, lead: int, sign: int) -> np.ndarray:
    """Made-up P10 (sign -1) or P90 (sign +1) around the median; the band widens with lead time."""
    grow = 1 + 0.15 * (lead - 1)
    if variable in ("tmax", "tmin"):
        return median + sign * 1.5 * grow
    if variable == "rain":
        return np.maximum(0, median * (1 + sign * 0.6 * grow) + (0.5 * grow if sign > 0 else 0))
    if variable == "rh":
        return np.clip(median + sign * 8 * grow, 0, 100)
    if variable == "wind":
        return np.maximum(0, median + sign * 1.2 * grow)
    return median + sign * 3 * grow


def values(variable: str, lat: np.ndarray, lon: np.ndarray, lead: int, product: str) -> np.ndarray:
    """Physical values of one product, over every cell."""
    median = field(variable, lat, lon, lead)
    if product == "ml_p50":
        return median
    if product == "ml_p10":
        return _band(variable, median, lead, -1)
    if product == "ml_p90":
        return _band(variable, median, lead, +1)
    if product == "ecmwf_raw":  # the raw model, with a small systematic bias
        if variable == "rain":
            return median * 1.25
        if variable in ("tmax", "tmin"):
            return median + 0.9
        return median
    raise ValueError(f"unknown product: {product}")


def pack_int16(physical: np.ndarray, scale: float, offset: float = 0.0) -> np.ndarray:
    """Round to Int16 like the website does (halves go up); NaN becomes -32768."""
    scaled = np.floor((np.asarray(physical, dtype=float) - offset) / scale + 0.5)
    packed = np.where(np.isfinite(scaled), np.clip(scaled, -32767, 32767), MISSING)
    return packed.astype("<i2")


def unpack_int16(raw: np.ndarray, scale: float, offset: float = 0.0) -> np.ndarray:
    raw = np.asarray(raw)
    return np.where(raw == MISSING, np.nan, raw.astype(float) * scale + offset)


def district_payloads(
    lat: np.ndarray, lon: np.ndarray, cell_district: np.ndarray, district_points: dict[int, tuple[float, float]]
) -> dict[int, dict]:
    """Per-district summary: the mean of the cells inside, or the nearest cell when a district has none.

    `cell_district` holds a district id per cell (-1 for none). Result shape is the one documented on the
    `forecast_districts` table.
    """
    members: dict[int, np.ndarray] = {}
    for did, (plat, plon) in district_points.items():
        idx = np.flatnonzero(cell_district == did)
        if idx.size == 0:
            idx = np.array([int(np.argmin((lat - plat) ** 2 + (lon - plon) ** 2))])
        members[did] = idx

    payloads: dict[int, dict] = {did: {} for did in members}
    for variable in VARIABLES:
        for lead in LEADS:
            fields = {p: values(variable, lat, lon, lead, p) for p in PRODUCTS}
            for did, idx in members.items():
                payloads[did].setdefault(variable, []).append(
                    {
                        "lead": lead,
                        "p10": round(float(fields["ml_p10"][idx].mean()), 2),
                        "p50": round(float(fields["ml_p50"][idx].mean()), 2),
                        "p90": round(float(fields["ml_p90"][idx].mean()), 2),
                        "raw": round(float(fields["ecmwf_raw"][idx].mean()), 2),
                    }
                )
    return payloads
