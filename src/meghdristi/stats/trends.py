"""RQ1: are rainfall extremes (and temperature) trending in the IMD record, and where? (blueprint section 4.4)

Method, per grid cell and annual index: Hamed-Rao modified Mann-Kendall (corrects the p-value for autocorrelation)
and the Theil-Sen slope in units per decade. Many cells are tested at once and neighbours are correlated, so the map
is judged with the Benjamini-Hochberg false discovery rate (Wilks 2016, alpha_FDR = 0.1), not cell by cell.
Region-level series get Mann-Kendall, Sen and a Pettitt change point; the 50-year return level of one-day rainfall
is compared between 1951-1990 and 1991-2025 with a pooled GEV and a bootstrap over years.

Annual indices follow ETCCDI: a wet day is at least 1 mm; R95/R99 count days above the cell's 95th/99th percentile
of wet days in 1961-1990. A cell-year needs 350 valid days. The zero-filled-rain QC rule is applied by `load_truth`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from meghdristi.stats import homogeneity

log = logging.getLogger(__name__)

BASE = (1961, 1990)
MIN_DAYS = 350
MIN_YEARS = 50
ALPHA_FDR = 0.1
WET_MM = 1.0
JJAS = (6, 7, 8, 9)
PERIOD_A, PERIOD_B = (1951, 1990), (1991, 2025)
RETURN_YEARS = 50
# Boxes (lat0, lat1, lon0, lon1). Central India approximates the domain of Roxy et al. (2017); their exact definition
# was not checked, so this is a comparison, not a replication.
REGIONS: dict[str, tuple[float, float, float, float]] = {
    "Central India": (18.0, 28.0, 74.5, 86.5),
    "Northeast India": (22.0, 29.5, 88.0, 97.5),
    "West Bengal and Gangetic plain": (21.5, 27.0, 84.0, 89.5),
    "West coast and Ghats": (8.0, 20.0, 72.5, 77.5),
    "Northwest India": (24.0, 34.0, 68.0, 78.0),
    "Peninsular interior": (9.0, 18.0, 76.0, 81.0),
}
RAIN_INDICES = ("prcptot", "jjas_total", "r1mm", "sdii", "rx1day", "r95_days", "r99_days")


@dataclass
class AnnualRain:
    years: np.ndarray
    idx: dict[str, np.ndarray]  # each (years, cells)
    ge100: np.ndarray  # days >= 100 mm per cell-year
    ge150: np.ndarray


def base_thresholds(rain: np.ndarray, dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Per-cell 95th and 99th percentile of base-period wet-day rainfall (NaN where there are too few wet days)."""
    sel = np.asarray((dates.year >= BASE[0]) & (dates.year <= BASE[1]))
    block = rain[sel].astype(np.float32)
    block[~(block >= WET_MM)] = np.nan
    enough = np.isfinite(block).sum(axis=0) >= 200
    p = np.full((2, block.shape[1]), np.nan, dtype=np.float32)
    p[:, enough] = np.nanpercentile(block[:, enough], [95, 99], axis=0)
    return p[0], p[1]


def annual_rain_indices(rain: np.ndarray, dates: pd.DatetimeIndex) -> AnnualRain:
    years = np.arange(dates.year.min(), dates.year.max() + 1)
    t95, t99 = base_thresholds(rain, dates)
    months = np.asarray(dates.month)
    yv = np.asarray(dates.year)
    n_cells = rain.shape[1]
    out = {k: np.full((len(years), n_cells), np.nan, dtype=np.float32) for k in RAIN_INDICES}
    ge100 = np.full((len(years), n_cells), np.nan, dtype=np.float32)
    ge150 = ge100.copy()
    for i, y in enumerate(years):
        rows = yv == y
        block = rain[rows]
        valid = np.isfinite(block)
        ok = valid.sum(axis=0) >= MIN_DAYS
        wet = valid & (block >= WET_MM)
        filled = np.where(valid, block, 0.0)
        prcp = np.where(wet, filled, 0.0).sum(axis=0)
        n_wet = wet.sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            out["prcptot"][i] = np.where(ok, prcp, np.nan)
            out["r1mm"][i] = np.where(ok, n_wet, np.nan)
            out["sdii"][i] = np.where(ok & (n_wet > 0), prcp / np.maximum(n_wet, 1), np.nan)
            out["rx1day"][i] = np.where(ok, np.where(valid, block, -np.inf).max(axis=0), np.nan)
            out["r95_days"][i] = np.where(ok & np.isfinite(t95), (wet & (block > t95)).sum(axis=0), np.nan)
            out["r99_days"][i] = np.where(ok & np.isfinite(t99), (wet & (block > t99)).sum(axis=0), np.nan)
            ge100[i] = np.where(ok, (valid & (block >= 100)).sum(axis=0), np.nan)
            ge150[i] = np.where(ok, (valid & (block >= 150)).sum(axis=0), np.nan)
        jj = np.isin(months[rows], JJAS)
        jv = valid[jj]
        out["jjas_total"][i] = np.where(jv.sum(axis=0) >= 120, np.where(jv, block[jj], 0.0).sum(axis=0), np.nan)
    out["rx1day"][~np.isfinite(out["rx1day"])] = np.nan
    return AnnualRain(years, out, ge100, ge150)


# --- trend tests -----------------------------------------------------------------------------------------------------


def benjamini_hochberg(p: np.ndarray, alpha: float = ALPHA_FDR) -> np.ndarray:
    """Mask of discoveries with the false discovery rate held at `alpha`; NaN p-values are never rejected."""
    p = np.asarray(p, dtype=float)
    ok = np.isfinite(p)
    reject = np.zeros(p.shape, dtype=bool)
    pv = p[ok]
    m = len(pv)
    if m == 0:
        return reject
    order = np.argsort(pv)
    passed = pv[order] <= alpha * (np.arange(1, m + 1) / m)
    cut = np.flatnonzero(passed).max() + 1 if passed.any() else 0
    rej = np.zeros(m, dtype=bool)
    rej[order[:cut]] = True
    reject[ok] = rej
    return reject


def trend_series(x: np.ndarray, years: np.ndarray, min_years: int = MIN_YEARS) -> dict:
    """Hamed-Rao modified Mann-Kendall and Sen slope per decade of one series (NaNs dropped)."""
    import pymannkendall as mk

    x = np.asarray(x, dtype=float)
    ok = np.isfinite(x)
    if ok.sum() < min_years or np.ptp(x[ok]) == 0:
        return {"slope_decade": np.nan, "p": np.nan, "z": np.nan, "n": int(ok.sum())}
    r = mk.hamed_rao_modification_test(x[ok])
    # pymannkendall's slope is per step of the compressed series; recompute against the real years
    slope = homogeneity.sen_slope_xy(years[ok], x[ok])
    return {"slope_decade": float(slope * 10.0), "p": float(r.p), "z": float(r.z), "n": int(ok.sum())}


def trend_map(values: np.ndarray, years: np.ndarray, min_years: int = MIN_YEARS) -> pd.DataFrame:
    """Trend of every column of `values` (years, cells): slope/decade, p, FDR-significant flag."""
    rows = [trend_series(values[:, j], years, min_years) for j in range(values.shape[1])]
    df = pd.DataFrame(rows)
    df["fdr_sig"] = benjamini_hochberg(df["p"].to_numpy())
    df["naive_sig"] = df["p"] < 0.05
    return df


def summarise_map(df: pd.DataFrame) -> dict:
    tested = int(df["p"].notna().sum())
    pos = df["z"] > 0  # direction from the test statistic: a count series can have a zero Sen slope and still trend
    return {
        "cells_tested": tested,
        "naive_sig_share": float(df["naive_sig"].sum() / max(tested, 1)),
        "fdr_sig_share": float(df["fdr_sig"].sum() / max(tested, 1)),
        "fdr_sig_increasing": int((df["fdr_sig"] & pos).sum()),
        "fdr_sig_decreasing": int((df["fdr_sig"] & ~pos & df["p"].notna()).sum()),
        "share_positive_z": float((pos & df["p"].notna()).sum() / max(tested, 1)),
    }


# --- regions ---------------------------------------------------------------------------------------------------------


def region_mask(lat: np.ndarray, lon: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    lat0, lat1, lon0, lon1 = box
    return (lat >= lat0) & (lat <= lat1) & (lon >= lon0) & (lon <= lon1)


def region_series(ann: AnnualRain, mask: np.ndarray) -> dict[str, np.ndarray]:
    """Area means of the indices over cells in the mask (cells with a value that year), plus summed heavy-day counts."""
    out = {k: np.nanmean(v[:, mask], axis=1) for k, v in ann.idx.items()}
    out["days_ge100_total"] = np.nansum(ann.ge100[:, mask], axis=1)
    out["days_ge150_total"] = np.nansum(ann.ge150[:, mask], axis=1)
    return out


def region_trends(ann: AnnualRain, lat: np.ndarray, lon: np.ndarray) -> pd.DataFrame:
    rows = []
    for name, box in REGIONS.items():
        mask = region_mask(lat, lon, box)
        series = region_series(ann, mask)
        for idx, x in series.items():
            t = trend_series(x, ann.years, min_years=MIN_YEARS)
            brk = homogeneity.pettitt(x)
            rows.append(
                {
                    "region": name, "index": idx, "cells": int(mask.sum()), "mean": float(np.nanmean(x)),
                    **t, "pettitt_year": int(ann.years[brk.index] + 1) if brk and brk.p < 0.05 else None,
                    "pettitt_p": brk.p if brk else np.nan,
                }
            )  # fmt: skip
    return pd.DataFrame(rows)


def roxy_comparison(ann: AnnualRain, lat: np.ndarray, lon: np.ndarray) -> pd.DataFrame:
    """Days at or above 150 mm in the central-India box, for 1951-2015 and for the whole record."""
    mask = region_mask(lat, lon, REGIONS["Central India"])
    x = np.nansum(ann.ge150[:, mask], axis=1)
    rows = []
    for label, (a, b) in (("1951-2015", (1951, 2015)), ("1951-2025", (1951, int(ann.years[-1])))):
        sel = (ann.years >= a) & (ann.years <= b)
        t = trend_series(x[sel], ann.years[sel], min_years=30)
        first = x[sel][: sel.sum() // 2].mean()
        last = x[sel][sel.sum() // 2 :].mean()
        rows.append(
            {
                "period": label,
                "events_per_year_first_half": float(first),
                "events_per_year_second_half": float(last),
                "slope_per_decade": t["slope_decade"],
                "p": t["p"],
            }
        )
    return pd.DataFrame(rows)


# --- return levels ---------------------------------------------------------------------------------------------------


def _gev_rl(sample: np.ndarray, years: int = RETURN_YEARS) -> float:
    from scipy import stats

    c, loc, scale = stats.genextreme.fit(sample)
    return float(stats.genextreme.ppf(1.0 - 1.0 / years, c, loc=loc, scale=scale))


def return_level_change(
    rx1day: np.ndarray, years: np.ndarray, mask: np.ndarray, n_boot: int = 150, max_cells: int = 100, seed: int = 0
) -> dict:
    """Ratio of the 50-year return level of one-day rainfall, 1991-2025 over 1951-1990, with a bootstrap CI.

    Each cell's yearly maximum is divided by its own mean (index-flood normalisation) and the cells of the region are
    pooled; years, not cells, are resampled so that the spatial dependence within a year is kept.
    """
    rng = np.random.default_rng(seed)
    cols = np.flatnonzero(mask & np.isfinite(rx1day).sum(axis=0).astype(bool))
    if len(cols) > max_cells:
        cols = rng.choice(cols, max_cells, replace=False)
    z = rx1day[:, cols] / np.nanmean(rx1day[:, cols], axis=0)
    ia = np.flatnonzero((years >= PERIOD_A[0]) & (years <= PERIOD_A[1]))
    ib = np.flatnonzero((years >= PERIOD_B[0]) & (years <= PERIOD_B[1]))

    def pooled(rows: np.ndarray) -> np.ndarray:
        v = z[rows].ravel()
        return v[np.isfinite(v)]

    est = _gev_rl(pooled(ib)) / _gev_rl(pooled(ia))
    boots = []
    for _ in range(n_boot):
        ra = rng.choice(ia, len(ia), replace=True)
        rb = rng.choice(ib, len(ib), replace=True)
        try:
            boots.append(_gev_rl(pooled(rb)) / _gev_rl(pooled(ra)))
        except Exception:  # a degenerate resample: skip it
            continue
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"ratio": est, "lo": float(lo), "hi": float(hi), "cells_used": int(len(cols)), "n_boot": len(boots)}


# --- temperature -----------------------------------------------------------------------------------------------------

MOUNTAIN_M = 1000.0  # IMD's 1-degree temperature is unreliable above this (reports/baselines_notes.md)


def native_nodes(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Cells that sit on a native IMD 1-degree temperature node (the other cells repeat their neighbour's value)."""
    return np.isclose((lat - 0.5) % 1, 0) & np.isclose((lon - 0.5) % 1, 0)


def annual_mean(x: np.ndarray, dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(years, (years, cells) annual means); a cell-year needs MIN_DAYS valid days."""
    years = np.arange(dates.year.min(), dates.year.max() + 1)
    yv = np.asarray(dates.year)
    out = np.full((len(years), x.shape[1]), np.nan, dtype=np.float32)
    for i, y in enumerate(years):
        block = x[yv == y]
        n = np.isfinite(block).sum(axis=0)
        with np.errstate(invalid="ignore"):
            out[i] = np.where(n >= MIN_DAYS, np.nanmean(block, axis=0), np.nan)
    return years, out
