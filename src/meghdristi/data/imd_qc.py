"""Quality control and homogeneity checks for the IMD gridded data (rain 0.25 deg, tmax/tmin 1 deg, 1951-2025).

Nothing is masked or altered: the checks produce counts, a list of events to review and a homogeneity verdict,
and the thresholds below are deliberately generous (a flag means "look at this", not "delete this").

Per year and variable
    completeness     calendar days present, cells with any data, share of non-missing values
    physical range   rain < 0 or > 400 mm/day; tmax outside [-30, 55] C; tmin outside [-40, 40] C
    consistency      tmin > tmax; day-to-day temperature jump > 15 C
    stuck values     the same value repeated (temperature >= 7 days, rain > 0 for >= 3 days)
Across years
    annual series    per-cell rainfall total and June-September total, per-cell mean tmax/tmin (>= 80% valid days)
    homogeneity      Pettitt and SNHT per cell, plus both on the cos(lat)-weighted all-India anomaly series
    network change   how many cells report data each year (the usual cause of artificial temperature breaks)

A break test also fires on a genuine trend, so a detection counts as an inhomogeneity only if the break years
cluster in space and time (reported as the share of significant cells whose break lies within 2 years of the mode).
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import data_dir, project_root
from meghdristi.stats.homogeneity import pettitt, sen_slope, snht

log = logging.getLogger(__name__)
warnings.filterwarnings("ignore", message="Mean of empty slice")
warnings.filterwarnings("ignore", message="All-NaN slice")

RAIN_MAX_MM = 400.0
TMAX_RANGE = (-30.0, 55.0)
TMIN_RANGE = (-40.0, 40.0)
SPIKE_C = 15.0
STUCK_TEMP_DAYS = 7
STUCK_RAIN_DAYS = 3
MIN_VALID_DAY_SHARE = 0.8
ALPHA = 0.01
MONSOON = (6, 7, 8, 9)
# A cell whose rain is exactly zero for a whole year is treated as zero-filled missing input (no real cell is that dry).
ZERO_ALWAYS_SHARE = 0.9  # zero in at least this share of the scanned years: effectively no data at all


def longest_run(a: np.ndarray, positive_only: bool = False) -> np.ndarray:
    """Longest run of identical consecutive finite values (in days) for every cell. `a` is (time, ...)."""
    run = np.zeros(a.shape[1:], dtype=np.int32)
    best = run.copy()
    for t in range(1, a.shape[0]):
        same = (a[t] == a[t - 1]) & np.isfinite(a[t])
        if positive_only:
            same &= a[t] > 0
        run = np.where(same, run + 1, 0)
        best = np.maximum(best, run)
    return best + 1


def _open(var: str, year: int) -> tuple[np.ndarray, pd.DatetimeIndex, np.ndarray, np.ndarray]:
    import xarray as xr

    with xr.open_dataset(data_dir("interim") / "imd" / var / f"{year}.nc") as ds:
        da = ds[var].astype("float32")
        return da.values, pd.DatetimeIndex(da["time"].values), da["lat"].values, da["lon"].values


def _calendar_issues(times: pd.DatetimeIndex, year: int) -> int:
    expected = 366 if pd.Timestamp(year=year, month=12, day=31).dayofyear == 366 else 365
    return abs(len(times) - expected) + int(times.has_duplicates) + int(not times.is_monotonic_increasing)


def scan_rain_year(year: int) -> dict:
    a, times, lat, lon = _open("rain", year)
    finite = np.isfinite(a)
    ever = finite.any(axis=0)
    flat = np.where(finite, a, -1.0).ravel()
    top = np.argpartition(flat, -3)[-3:]
    events = []
    for k in top:
        t, i, j = np.unravel_index(k, a.shape)
        events.append((times[t].date().isoformat(), float(lat[i]), float(lon[j]), float(a[t, i, j])))
    monsoon = np.isin(times.month, MONSOON)
    return {
        "row": {
            "var": "rain",
            "year": year,
            "days": len(times),
            "calendar_issues": _calendar_issues(times, year),
            "cells": int(ever.sum()),
            "valid_share": float(finite.sum() / max(ever.sum() * len(times), 1)),
            "n_negative": int((a < 0).sum()),
            "n_over_max": int((a > RAIN_MAX_MM).sum()),
            "stuck_cells": int((longest_run(a, positive_only=True) >= STUCK_RAIN_DAYS)[ever].sum()),
            "zero_year_cells": int((np.nansum(a, axis=0) == 0)[ever].sum()),
            "max_value": float(np.nanmax(a)),
        },
        "annual": np.where(ever, np.nansum(a, axis=0), np.nan),
        "season": np.where(ever, np.nansum(a[monsoon], axis=0), np.nan),
        "events": events,
    }


def scan_temp_year(year: int) -> list[dict]:
    """Rows for tmax and tmin of one year, plus the annual mean grids (under the key 'annual')."""
    out: dict[str, dict] = {}
    data = {v: _open(v, year) for v in ("tmax", "tmin")}
    tmax, tmin = data["tmax"][0], data["tmin"][0]
    both = np.isfinite(tmax) & np.isfinite(tmin)
    gt = int((tmin[both] > tmax[both]).sum())
    for var, (a, times, _, _) in data.items():
        finite = np.isfinite(a)
        lo, hi = TMAX_RANGE if var == "tmax" else TMIN_RANGE
        ever = finite.any(axis=0)
        valid_days = finite.sum(axis=0)
        enough = valid_days >= MIN_VALID_DAY_SHARE * len(times)
        jumps = np.abs(np.diff(a, axis=0))
        mean = np.where(enough, np.nanmean(np.where(finite, a, np.nan), axis=0), np.nan)
        out[var] = {
            "row": {
                "var": var,
                "year": year,
                "days": len(times),
                "calendar_issues": _calendar_issues(times, year),
                "cells": int(ever.sum()),
                "cells_reporting": int(enough.sum()),
                "valid_share": float(finite.sum() / max(ever.sum() * len(times), 1)),
                "n_out_of_range": int(((a < lo) | (a > hi)).sum()),
                "n_tmin_gt_tmax": gt,
                "n_spikes": int((jumps > SPIKE_C).sum()),
                "stuck_cells": int((longest_run(a) >= STUCK_TEMP_DAYS)[ever].sum()),
                "max_value": float(np.nanmax(a)),
            },
            "annual": mean,
        }
    return [out["tmax"], out["tmin"]]


@dataclass
class Scan:
    rows: pd.DataFrame
    annual: dict[str, np.ndarray]  # name -> (years, lat, lon)
    years: list[int]
    lat: dict[str, np.ndarray]
    lon: dict[str, np.ndarray]
    events: pd.DataFrame


def scan_all(years: range | list[int] | None = None) -> Scan:
    root = data_dir("interim") / "imd"
    if years is None:
        have = [{int(p.stem) for p in (root / v).glob("*.nc")} for v in ("rain", "tmax", "tmin")]
        years = sorted(set.intersection(*have))
    years = list(years)
    rows: list[dict] = []
    annual: dict[str, list[np.ndarray]] = {"rain_annual": [], "rain_jjas": [], "tmax": [], "tmin": []}
    events: list[dict] = []
    for y in years:
        r = scan_rain_year(y)
        rows.append(r["row"])
        annual["rain_annual"].append(r["annual"])
        annual["rain_jjas"].append(r["season"])
        events += [{"year": y, "date": d, "lat": la, "lon": lo, "mm": mm} for d, la, lo, mm in r["events"]]
        t_max, t_min = scan_temp_year(y)
        rows += [t_max["row"], t_min["row"]]
        annual["tmax"].append(t_max["annual"])
        annual["tmin"].append(t_min["annual"])
        log.info("scanned %d", y)
    _, _, lat_r, lon_r = _open("rain", years[0])
    _, _, lat_t, lon_t = _open("tmax", years[0])
    return Scan(
        rows=pd.DataFrame(rows),
        annual={k: np.stack(v) for k, v in annual.items()},
        years=years,
        lat={"rain": lat_r, "temp": lat_t},
        lon={"rain": lon_r, "temp": lon_t},
        events=pd.DataFrame(events).sort_values("mm", ascending=False).reset_index(drop=True),
    )


def zero_filled_years(annual: np.ndarray) -> np.ndarray:
    """Boolean (year, lat, lon): True where a cell has data but its whole-year rainfall is exactly 0 mm."""
    return np.asarray(annual) == 0


def zero_filled_cells(annual: np.ndarray, lat: np.ndarray, lon: np.ndarray, years: list[int]) -> pd.DataFrame:
    """One row per cell with at least one all-zero year: counts, share of years, first and last such year."""
    zero = zero_filled_years(annual)
    count = zero.sum(axis=0)
    iy, ix = np.nonzero(count > 0)
    ys = np.asarray(years)
    rows = []
    for i, j in zip(iy, ix, strict=True):
        hit = ys[zero[:, i, j]]
        rows.append(
            {
                "lat": float(lat[i]),
                "lon": float(lon[j]),
                "zero_years": int(count[i, j]),
                "share_of_years": float(count[i, j] / len(years)),
                "first_year": int(hit[0]),
                "last_year": int(hit[-1]),
            }
        )
    cols = ["lat", "lon", "zero_years", "share_of_years", "first_year", "last_year"]
    frame = pd.DataFrame(rows, columns=cols)
    frame["always_zero"] = frame["share_of_years"] >= ZERO_ALWAYS_SHARE
    return frame.sort_values(["zero_years", "lat", "lon"], ascending=[False, True, True]).reset_index(drop=True)


def area_anomaly(series: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """cos(lat)-weighted mean of per-cell anomalies. series: (years, lat, lon) with NaN where missing.

    Anomalies are taken against each cell's own mean, so a change in which cells report does not by itself shift
    the result. Cells with fewer than 20 valid years are ignored.
    """
    valid = np.isfinite(series).sum(axis=0) >= 20
    mean = np.nanmean(np.where(valid, series, np.nan), axis=0)
    anom = np.where(valid, series - mean, np.nan)
    w = np.broadcast_to(np.cos(np.deg2rad(lat))[None, :, None], anom.shape)
    num = np.nansum(np.where(np.isfinite(anom), anom * w, 0.0), axis=(1, 2))
    den = np.where(np.isfinite(anom), w, 0.0).sum(axis=(1, 2))
    return np.where(den > 0, num / np.maximum(den, 1e-9), np.nan)


def cell_homogeneity(series: np.ndarray, years: list[int]) -> pd.DataFrame:
    """Pettitt + SNHT for every cell with enough years. series: (years, lat, lon)."""
    ny = series.shape[0]
    flat = series.reshape(ny, -1)
    rows = []
    for c in range(flat.shape[1]):
        x = flat[:, c]
        pt, sn = pettitt(x), snht(x)
        if pt is None or sn is None:
            continue
        rows.append(
            {
                "cell": c,
                "pettitt_year": years[pt.index],
                "pettitt_p": pt.p,
                "pettitt_shift": pt.shift,
                "snht_year": years[sn.index],
                "snht_p": sn.p,
                "snht_shift": sn.shift,
                "sen_per_decade": sen_slope(x) * 10,
            }
        )
    return pd.DataFrame(rows)


def detrend(x: np.ndarray) -> np.ndarray:
    """Remove the Theil-Sen linear trend, so a remaining break is a step or slope change beyond a steady trend."""
    x = np.asarray(x, dtype=float)
    r = x - sen_slope(x) * np.arange(len(x))
    return r - np.nanmedian(r)


def constant_network_anomaly(series: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Area anomaly using only cells that report in every year (immune to changes in the reporting network)."""
    full = np.isfinite(series).all(axis=0)
    return area_anomaly(np.where(full[None], series, np.nan), lat)


def detrended_cell_summary(series: np.ndarray, years: list[int]) -> dict:
    """Pettitt on the detrended series of every cell: how many still show a break at ALPHA."""
    ny = series.shape[0]
    flat = series.reshape(ny, -1)
    hits = []
    n = 0
    for c in range(flat.shape[1]):
        if np.isfinite(flat[:, c]).sum() < 20:
            continue
        n += 1
        b = pettitt(detrend(flat[:, c]))
        if b is not None and b.p < ALPHA:
            hits.append(years[b.index])
    return {"cells": n, "significant": len(hits), "share": len(hits) / max(n, 1), "years": hits}


def network_changes(rows: pd.DataFrame, min_change: int = 3) -> pd.DataFrame:
    """Years in which the number of reporting temperature cells changed by at least `min_change`."""
    n = rows[rows["var"] == "tmax"].set_index("year")["cells_reporting"].astype(int)
    d = n.diff().dropna().astype(int)
    return pd.DataFrame({"year": d.index, "change": d.values, "cells": n.loc[d.index].values}).query(
        "abs(change) >= @min_change"
    ).reset_index(drop=True)


def summarize_breaks(h: pd.DataFrame, test: str) -> dict:
    """Share of cells with a significant break and how tightly the break years cluster."""
    sig = h[h[f"{test}_p"] < ALPHA]
    out = {"cells": len(h), "significant": len(sig), "share": len(sig) / max(len(h), 1)}
    if len(sig):
        counts = sig[f"{test}_year"].value_counts()
        mode = int(counts.index[0])
        out["mode_year"] = mode
        out["share_within_2y_of_mode"] = float((sig[f"{test}_year"].sub(mode).abs() <= 2).mean())
        out["median_abs_shift"] = float(sig[f"{test}_shift"].abs().median())
    return out


def run_qc(years: range | list[int] | None = None) -> dict:
    scan = scan_all(years)
    out_dir = data_dir("interim") / "qc"
    out_dir.mkdir(parents=True, exist_ok=True)
    scan.rows.to_csv(out_dir / "imd_yearly_checks.csv", index=False)
    scan.events.head(25).to_csv(out_dir / "imd_top_rain_events.csv", index=False)

    zero_cells = zero_filled_cells(scan.annual["rain_annual"], scan.lat["rain"], scan.lon["rain"], scan.years)
    zero_cells.to_csv(out_dir / "imd_zero_filled_cells.csv", index=False)
    result: dict = {
        "scan": scan,
        "homogeneity": {},
        "zero_filled": {
            "cells": zero_cells,
            "by_year": pd.Series(
                zero_filled_years(scan.annual["rain_annual"]).sum(axis=(1, 2)), index=scan.years, name="cells"
            ),
        },
    }
    names = {"rain_annual": "rain", "rain_jjas": "rain", "tmax": "temp", "tmin": "temp"}
    for name, grid in names.items():
        series = scan.annual[name]
        area = area_anomaly(series, scan.lat[grid])
        cell = cell_homogeneity(series, scan.years)
        cell.to_csv(out_dir / f"imd_homogeneity_{name}.csv", index=False)
        pt, sn = pettitt(area), snht(area)
        flat = detrend(area)
        const = constant_network_anomaly(series, scan.lat[grid])
        result["homogeneity"][name] = {
            "area_series": area,
            "area_pettitt": pt,
            "area_snht": sn,
            "area_sen_per_decade": sen_slope(area) * 10,
            "area_detrended_pettitt": pettitt(flat),
            "area_detrended_snht": snht(flat),
            "constant_network_pettitt": pettitt(const),
            "constant_network_cells": int(np.isfinite(series).all(axis=0).sum()),
            "cell_detrended": detrended_cell_summary(series, scan.years),
            "cell_pettitt": summarize_breaks(cell, "pettitt"),
            "cell_snht": summarize_breaks(cell, "snht"),
            "cell_table": cell,
        }
        log.info("homogeneity %s done", name)
    return result


def report_path() -> Path:
    return project_root() / "reports" / "imd_qc.md"
