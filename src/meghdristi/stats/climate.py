"""Humid heat from ERA5-Land, a second opinion on the IMD heavy-rain step, and the data behind the climate explorer.

Trends use the same method as `trends.py` (Hamed-Rao modified Mann-Kendall, Sen slope, false discovery rate 0.1).
Humid heat is judged from 1980, when satellites begin to constrain the reanalysis, and only below 1,000 m, where the
wet-bulb formula applies. The rain check uses the whole 1951-2025 record.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import project_root
from meghdristi.stats import homogeneity
from meghdristi.stats import trends as T

log = logging.getLogger(__name__)

HEAT_YEARS = (1980, 2025)
HEAT_MIN_YEARS = 40
LOWLAND_M = 1000.0
# Thresholds of the rain check, mm, with the name of the matching ERA5-Land band.
RAIN_THRESHOLDS = {64.5: "r64", 100.0: "r100", 150.0: "r150"}
STEP_YEAR = 1981  # where the IMD central-India heavy-rain series breaks (reports/trends_imd_notes.md)


@dataclass
class Yearly:
    years: np.ndarray
    values: dict[str, np.ndarray]  # band -> (years, cells)

    def between(self, first: int, last: int) -> Yearly:
        keep = (self.years >= first) & (self.years <= last)
        return Yearly(self.years[keep], {k: v[keep] for k, v in self.values.items()})


def grid_index(lat: np.ndarray, lon: np.ndarray, grid_lat: np.ndarray, grid_lon: np.ndarray) -> tuple:
    """Row and column of each cell in a regular grid that holds it exactly; raises if any cell is off the grid."""
    iy = np.round((grid_lat[0] - lat) / (grid_lat[0] - grid_lat[1])).astype(int)
    ix = np.round((lon - grid_lon[0]) / (grid_lon[1] - grid_lon[0])).astype(int)
    if not (np.allclose(grid_lat[iy], lat, atol=1e-3) and np.allclose(grid_lon[ix], lon, atol=1e-3)):
        raise ValueError("cells do not sit on the grid")
    return iy, ix


def load_era(lat: np.ndarray, lon: np.ndarray, years: range | None = None) -> Yearly:
    """The yearly ERA5-Land figures at the given cells."""
    from meghdristi.data import gee_heat as H

    years = years or H.YEARS
    iy, ix = grid_index(lat, lon, H.GRID.lat, H.GRID.lon)
    out = {name: np.full((len(years), len(lat)), np.nan, dtype=np.float32) for name in H.BANDS}
    for n, year in enumerate(years):
        with np.load(H.raw_dir() / f"annual_{year}.npz") as f:
            values, bands = f["values"], [str(b) for b in f["bands"]]
        for name in H.BANDS:
            out[name][n] = values[bands.index(name), iy, ix]
    short = np.array([y % 4 == 0 for y in years], dtype=float) + 365
    with np.errstate(invalid="ignore"):
        bad = np.nanmin(out["days"], axis=1) < short - 1
    if bad.any():
        raise ValueError(f"incomplete years: {np.asarray(years)[bad].tolist()}")
    return Yearly(np.asarray(years), out)


def area_series(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Mean over the masked cells, per year."""
    with np.errstate(invalid="ignore"):
        return np.nanmean(values[:, mask], axis=1)


def series_row(x: np.ndarray, years: np.ndarray, min_years: int) -> dict:
    """Mean, trend and change point of one yearly series."""
    t = T.trend_series(x, years, min_years=min_years)
    brk = homogeneity.pettitt(x)
    return {
        "mean": float(np.nanmean(x)),
        "slope_decade": t["slope_decade"],
        "p": t["p"],
        "break_year": int(years[brk.index] + 1) if brk and brk.p < 0.05 else None,
    }


def region_masks(lat: np.ndarray, lon: np.ndarray, low: np.ndarray) -> dict[str, np.ndarray]:
    masks = {"All India": low.copy()}
    for name, box in T.REGIONS.items():
        masks[name] = T.region_mask(lat, lon, box) & low
    return masks


def heat_regions(era: Yearly, masks: dict[str, np.ndarray]) -> pd.DataFrame:
    rows = []
    for region, mask in masks.items():
        for band in ("tw_season", "tw_max", "tw28", "tw30", "t40"):
            x = area_series(era.values[band], mask)
            rows.append({"region": region, "index": band, **series_row(x, era.years, HEAT_MIN_YEARS)})
    return pd.DataFrame(rows)


def rain_check(era: Yearly, imd_counts: dict[float, np.ndarray], masks: dict[str, np.ndarray]) -> pd.DataFrame:
    """Heavy-rain days summed over each region: IMD gauges against ERA5-Land, before and after the step year.

    `r_change` is the correlation of year-to-year changes, which a shared trend or step cannot inflate.
    """
    rows = []
    for region, mask in masks.items():
        for mm, band in RAIN_THRESHOLDS.items():
            pair = {
                "IMD": np.nansum(imd_counts[mm][:, mask], axis=1),
                "ERA5-Land": np.nansum(era.values[band][:, mask], axis=1),
            }
            with np.errstate(invalid="ignore", divide="ignore"):
                r = float(np.corrcoef(np.diff(pair["IMD"]), np.diff(pair["ERA5-Land"]))[0, 1])
            for source, x in pair.items():
                before, after = x[era.years < STEP_YEAR].mean(), x[era.years >= STEP_YEAR].mean()
                rows.append(
                    {
                        "region": region, "mm": mm, "source": source, "before": float(before), "after": float(after),
                        "ratio": float(after / before) if before > 0 else np.nan, "r_change": r,
                        **series_row(x, era.years, T.MIN_YEARS),
                    }
                )  # fmt: skip
    return pd.DataFrame(rows)


def layer(
    key: str, title: str, unit: str, note: str, values: np.ndarray, years: np.ndarray, mask: np.ndarray, min_years: int
) -> dict:
    """One explorer layer: the trend in every cell of `mask`, and the all-India yearly series."""
    trend = T.trend_map(values[:, mask], years, min_years=min_years)
    slope = np.full(values.shape[1], np.nan)
    slope[mask] = trend["slope_decade"].to_numpy()
    # A count that never changes (no such day in any year) gets no test; its trend is zero, not missing data.
    block = values[:, mask]
    constant = np.isfinite(block).all(axis=0) & (np.ptp(np.nan_to_num(block), axis=0) == 0)
    slope[np.flatnonzero(mask)[constant]] = 0.0
    sig = np.zeros(values.shape[1], dtype=bool)
    sig[mask] = trend["fdr_sig"].to_numpy()
    series = area_series(values, mask)
    log.info("layer %s: %d cells, %d significant", key, int(np.isfinite(slope).sum()), int(sig.sum()))
    return {
        "id": key,
        "title": title,
        "unit": unit,
        "note": note,
        "from": int(years[0]),
        "to": int(years[-1]),
        "slope": [None if not np.isfinite(v) else round(float(v), 3) for v in slope],
        "significant": "".join("1" if s else "0" for s in sig),
        "series": [None if not np.isfinite(v) else round(float(v), 2) for v in series],
        "india": {
            k: (None if v is None or not np.isfinite(v) else v) for k, v in series_row(series, years, min_years).items()
        },
    }


def build_layers(era: Yearly, ann: T.AnnualRain, temps: dict[str, np.ndarray], low: np.ndarray) -> list[dict]:
    everywhere = np.ones(len(low), dtype=bool)
    heat = era.between(*HEAT_YEARS)
    imd = "India Meteorological Department records"
    land = "ERA5-Land, land below 1,000 m"
    return [
        layer("rain_total", "Yearly rainfall", "mm", imd, ann.idx["prcptot"], ann.years, everywhere, T.MIN_YEARS),
        layer("very_wet", "Very wet days", "days",
              f"{imd}. Days wetter than 19 in 20 rainy days at that place in 1961-1990",
              ann.idx["r95_days"], ann.years, everywhere, T.MIN_YEARS),
        layer("wettest", "Wettest day of the year", "mm", imd, ann.idx["rx1day"], ann.years, everywhere, T.MIN_YEARS),
        layer("tmax", "Maximum temperature", "°C", f"{imd}. Land below 1,000 m",
              temps["tmax"], ann.years, low, T.MIN_YEARS),
        layer("tmin", "Minimum temperature", "°C", f"{imd}. Land below 1,000 m",
              temps["tmin"], ann.years, low, T.MIN_YEARS),
        layer("humid_days", "Very muggy days", "days",
              f"{land}. Days when heat and humidity together (wet-bulb) reach 28 °C",
              heat.values["tw28"], heat.years, low, HEAT_MIN_YEARS),
        layer("wet_bulb", "Summer heat with humidity", "°C",
              f"{land}. Daily peak of heat and humidity together (wet-bulb), April to September average",
              heat.values["tw_season"], heat.years, low, HEAT_MIN_YEARS),
        layer("hot_days", "Days of 40 °C or more", "days", land, heat.values["t40"], heat.years, low, HEAT_MIN_YEARS),
    ]  # fmt: skip


def run(out: Path | None = None) -> Path:
    from meghdristi.models.truth import load_truth
    from meghdristi.stats.climate_report import write

    out = out or project_root() / "reports"
    tr = load_truth(start="1951-01-01", variables=("rain", "tmax", "tmin"))
    lat, lon = tr.cells["lat"].to_numpy(), tr.cells["lon"].to_numpy()
    low = tr.cells["elev_mean"].to_numpy() < LOWLAND_M
    era = load_era(lat, lon)
    ann = T.annual_rain_indices(tr.data["rain"], tr.dates)
    if not np.array_equal(ann.years, era.years):
        raise ValueError("IMD and ERA5-Land years differ")

    years_of_day = np.asarray(tr.dates.year)
    counts = {
        mm: np.stack([(tr.data["rain"][years_of_day == y] >= mm).sum(axis=0) for y in ann.years]).astype(float)
        for mm in RAIN_THRESHOLDS
    }
    for c in counts.values():  # a cell-year without enough days has no count, here as in the other indices
        c[~np.isfinite(ann.idx["prcptot"])] = np.nan
    temps = {v: T.annual_mean(tr.data[v], tr.dates)[1] for v in ("tmax", "tmin")}

    masks = region_masks(lat, lon, low)
    heat = heat_regions(era.between(*HEAT_YEARS), masks)
    everywhere = region_masks(lat, lon, np.ones(len(lat), dtype=bool))
    rain = rain_check(era, counts, everywhere)
    layers = build_layers(era, ann, temps, low)

    web = project_root() / "web" / "public" / "data" / "climate-trends.json"
    payload = {
        "lat": [round(float(v), 2) for v in lat],
        "lon": [round(float(v), 2) for v in lon],
        "layers": layers,
    }
    web.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    log.info("wrote %s (%.0f KB)", web, web.stat().st_size / 1024)
    return write(out, heat, rain, layers, {"lat": lat, "lon": lon}, era, counts)
