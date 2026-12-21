"""Exploratory statistics on the IMD cube (blueprint section 4.3, pass 1).

Everything works on arrays shaped (time, cell) in `cell_id` order, so results line up with the `cells` table. The
climatology baseline is 1991-2020 (configs/periods.yaml). Temperatures are a 1 degree product: statistics that
depend on spatial detail (correlation versus distance) use only the native 1 degree nodes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from meghdristi.config import load_config

WET_MM = 1.0  # a wet day: at least 1 mm (WMO convention)
JJAS = (6, 7, 8, 9)
EARTH_KM = 6371.0


# --- loading ---------------------------------------------------------------------------------------------------------


class Cells:
    """Land cells of the cube in cell_id order: grid indices and coordinates."""

    def __init__(self, cube: xr.Dataset):
        cid = cube["cell_id"].values
        iy, ix = np.nonzero(cid >= 0)
        order = np.argsort(cid[iy, ix])
        self.iy, self.ix = iy[order], ix[order]
        self.lat = cube["lat"].values[self.iy]
        self.lon = cube["lon"].values[self.ix]
        self.n = self.iy.size
        self.shape = cid.shape
        self.lat_axis = cube["lat"].values
        self.lon_axis = cube["lon"].values

    def to_grid(self, values: np.ndarray) -> np.ndarray:
        """Per-cell vector to a (lat, lon) array with NaN off the land mask."""
        out = np.full(self.shape, np.nan, dtype="float32")
        out[self.iy, self.ix] = values
        return out

    @property
    def native_1deg(self) -> np.ndarray:
        """Boolean mask of cells that sit on a native IMD 1 degree temperature node (x.5, y.5)."""
        return (np.isclose((self.lat - 0.5) % 1, 0)) & (np.isclose((self.lon - 0.5) % 1, 0))


def load(cube: xr.Dataset, var: str, years: tuple[int, int], cells: Cells) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """(time index, array of shape (time, cell)) for the given inclusive year range."""
    sub = cube[var].sel(time=slice(f"{years[0]}-01-01", f"{years[1]}-12-31"))
    return pd.DatetimeIndex(sub["time"].values), sub.values[:, cells.iy, cells.ix]


def baseline_years() -> tuple[int, int]:
    lo, hi = load_config("periods")["climatology_baseline"]
    return int(lo), int(hi)


def doy_index(times: pd.DatetimeIndex) -> np.ndarray:
    """0..364 day-of-year index on a 365-day calendar; 29 February shares the index of 28 February."""
    doy = times.dayofyear.to_numpy()
    leap = times.is_leap_year
    idx = doy - 1
    idx = np.where(leap & (doy == 60), 58, np.where(leap & (doy > 60), doy - 2, idx))
    return idx.astype(int)


# --- climatologies ---------------------------------------------------------------------------------------------------


def daily_climatology(x: np.ndarray, idx: np.ndarray, harmonics: int = 4, floor_zero: bool = False) -> np.ndarray:
    """(365, cell) mean annual cycle, smoothed with a few harmonics. Cells with gaps in the raw cycle stay NaN."""
    raw = np.full((365, x.shape[1]), np.nan, dtype="float64")
    for k in range(365):
        rows = x[idx == k]
        if rows.size:
            with np.errstate(all="ignore"):
                raw[k] = np.nanmean(rows, axis=0)
    t = 2 * np.pi * np.arange(365) / 365
    cols = [np.ones(365)]
    for h in range(1, harmonics + 1):
        cols += [np.cos(h * t), np.sin(h * t)]
    design = np.column_stack(cols)
    ok = np.isfinite(raw).all(axis=0)
    out = np.full_like(raw, np.nan)
    if ok.any():
        coef, *_ = np.linalg.lstsq(design, raw[:, ok], rcond=None)
        out[:, ok] = design @ coef
    if floor_zero:
        out = np.maximum(out, 0.0)
    return out.astype("float32")


def anomalies(x: np.ndarray, idx: np.ndarray, clim: np.ndarray) -> np.ndarray:
    return x - clim[idx]


def month_means(x: np.ndarray, times: pd.DatetimeIndex, total: bool = False, n_years: int = 1) -> np.ndarray:
    """(12, cell) mean of daily values per calendar month; with total=True the average monthly sum per year."""
    out = np.full((12, x.shape[1]), np.nan, dtype="float64")
    for m in range(1, 13):
        rows = x[times.month == m]
        with np.errstate(all="ignore"):
            out[m - 1] = np.nansum(rows, axis=0) / n_years if total else np.nanmean(rows, axis=0)
    return out


def gamma_shape_scale(wet: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-cell gamma shape and scale of wet-day amounts (columns), by Thom's closed-form maximum likelihood."""
    with np.errstate(all="ignore"):
        mean = np.nanmean(wet, axis=0)
        a = np.log(mean) - np.nanmean(np.log(wet), axis=0)
        shape = (1 + np.sqrt(1 + 4 * a / 3)) / (4 * a)
    return shape, mean / shape


def rain_statistics(x: np.ndarray, times: pd.DatetimeIndex) -> pd.DataFrame:
    """Cell-level rainfall climatology over the baseline: totals, wet-day frequency and intensity, tail, gamma fit."""
    from scipy import stats

    n_years = len(set(times.year))
    valid = np.isfinite(x)
    wet = valid & (x >= WET_MM)
    wet_amounts = np.where(wet, x, np.nan)
    jjas = np.isin(times.month, JJAS)
    with np.errstate(all="ignore"):
        annual = np.nansum(x, axis=0) / n_years
        jjas_total = np.nansum(x[jjas], axis=0) / n_years
        freq = wet.sum(0) / valid.sum(0)
        sdii = np.nanmean(wet_amounts, axis=0)
        p95 = np.nanpercentile(wet_amounts, 95, axis=0)
        p99 = np.nanpercentile(wet_amounts, 99, axis=0)
        r95_share = np.nansum(np.where(x > p95, x, 0.0), axis=0) / np.nansum(x, axis=0)
        wmax = np.nanmax(x, axis=0)
    shape, scale = gamma_shape_scale(wet_amounts)
    with np.errstate(all="ignore"):
        # The data only holds days >= WET_MM, so compare with the gamma quantile of the same truncated population.
        below = stats.gamma.cdf(WET_MM, shape, scale=scale)
        gamma_p99 = stats.gamma.ppf(below + 0.99 * (1 - below), shape, scale=scale)
    return pd.DataFrame(
        {
            "rain_annual_mm": annual,
            "rain_jjas_mm": jjas_total,
            "jjas_share": jjas_total / annual,
            "wet_day_freq": freq,
            "sdii_mm": sdii,
            "wet_p95_mm": p95,
            "wet_p99_mm": p99,
            "r95_share": r95_share,
            "max_day_mm": wmax,
            "gamma_shape": shape,
            "gamma_scale": scale,
            "gamma_p99_mm": gamma_p99,
            "tail_ratio_p99": p99 / gamma_p99,
        }
    )


def temperature_statistics(tx: np.ndarray, tn: np.ndarray, times: pd.DatetimeIndex) -> pd.DataFrame:
    mx = month_means(tx, times)
    mn = month_means(tn, times)
    with np.errstate(all="ignore"):
        return pd.DataFrame(
            {
                "tmax_mean": np.nanmean(tx, axis=0),
                "tmin_mean": np.nanmean(tn, axis=0),
                "tmax_hottest_month": np.where(
                    np.isfinite(mx).all(0), np.nanargmax(np.nan_to_num(mx, nan=-99), 0) + 1, 0
                ),
                "tmax_range": np.nanmax(mx, 0) - np.nanmin(mx, 0),
                "tmin_range": np.nanmax(mn, 0) - np.nanmin(mn, 0),
                "dtr_mean": np.nanmean(tx - tn, axis=0),
            }
        )


# --- autocorrelation -------------------------------------------------------------------------------------------------


def lagged_acf(anom: np.ndarray, max_lag: int, season: np.ndarray | None = None) -> np.ndarray:
    """(max_lag, cell) lag-k autocorrelation of daily anomalies; pairs must both lie in `season` if given."""
    ok = np.isfinite(anom)
    if season is not None:
        ok &= season[:, None]
    a0 = np.where(ok, anom, 0.0)
    var = (a0**2).sum(0) / np.maximum(ok.sum(0), 1)
    out = np.full((max_lag, anom.shape[1]), np.nan)
    for k in range(1, max_lag + 1):
        both = ok[:-k] & ok[k:]
        cov = (a0[:-k] * a0[k:] * both).sum(0) / np.maximum(both.sum(0), 1)
        with np.errstate(all="ignore"):
            out[k - 1] = cov / var
    return out


def haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dl = p2 - p1, np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def correlation_by_distance(
    anom: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    rows: np.ndarray | None = None,
    bin_km: float = 100.0,
    max_km: float = 2500.0,
) -> pd.DataFrame:
    """Mean correlation of daily anomalies between cell pairs by distance (pairs sharing >= 200 days)."""
    x = anom if rows is None else anom[rows]
    ok = np.isfinite(x)
    z = np.where(ok, x, 0.0)
    n = ok.astype("float64").T @ ok.astype("float64")
    cov = z.T @ z
    sd = np.sqrt(np.diag(cov) / np.maximum(ok.sum(0), 1))
    with np.errstate(all="ignore"):
        corr = (cov / np.maximum(n, 1)) / np.outer(sd, sd)
    dist = haversine_km(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    iu = np.triu_indices(len(lat), k=1)
    d, c, nn = dist[iu], corr[iu], n[iu]
    keep = np.isfinite(c) & (nn >= 200) & (d <= max_km)
    edges = np.arange(0, max_km + bin_km, bin_km)
    which = np.digitize(d[keep], edges) - 1
    frame = pd.DataFrame({"bin": which, "corr": c[keep]}).groupby("bin")["corr"].agg(["mean", "count"])
    frame.index = edges[frame.index.to_numpy()] + bin_km / 2
    return frame.rename(columns={"mean": "corr", "count": "pairs"}).rename_axis("distance_km")


def efolding_km(curve: pd.DataFrame) -> float:
    """Distance at which the correlation first falls below 1/e (linear interpolation); NaN if it never does."""
    d, c = curve.index.to_numpy(), curve["corr"].to_numpy()
    below = np.flatnonzero(c < 1 / np.e)
    if below.size == 0:
        return float("nan")
    j = below[0]
    if j == 0:
        return float(d[0])
    return float(d[j - 1] + (c[j - 1] - 1 / np.e) / (c[j - 1] - c[j]) * (d[j] - d[j - 1]))


# --- EOF -------------------------------------------------------------------------------------------------------------


def pentad_anomalies(x: np.ndarray, times: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """JJAS rainfall summed in 24 pentads per year, minus the mean of each pentad. Returns (anomalies, years)."""
    years = sorted(set(times.year))
    rows = []
    for y in years:
        sel = (times.year == y) & np.isin(times.month, JJAS)
        block = x[sel][:120]
        if block.shape[0] < 120:
            continue
        rows.append(np.nansum(block.reshape(24, 5, -1), axis=1))
    sums = np.stack(rows)  # (year, pentad, cell)
    anom = sums - sums.mean(axis=0, keepdims=True)
    return anom.reshape(-1, x.shape[1]), np.array(years[: len(rows)])


def eof(anom: np.ndarray, lat: np.ndarray, n_modes: int = 3) -> dict:
    """EOFs of the (sample, cell) anomaly matrix with sqrt(cos lat) weights; patterns scaled to the data."""
    w = np.sqrt(np.cos(np.radians(lat)))
    u, s, vt = np.linalg.svd(anom * w, full_matrices=False)
    var = s**2 / np.sum(s**2)
    patterns = vt[:n_modes] / w
    pcs = u[:, :n_modes] * s[:n_modes]
    for k in range(n_modes):  # sign convention: the largest-magnitude loading is positive
        if patterns[k][np.nanargmax(np.abs(patterns[k]))] < 0:
            patterns[k] *= -1
            pcs[:, k] *= -1
    return {"explained": var[:n_modes], "patterns": patterns, "pcs": pcs, "eigenvalues": s[:n_modes] ** 2}


# --- case studies ----------------------------------------------------------------------------------------------------


def window_total(x: np.ndarray, times: pd.DatetimeIndex, start: str, end: str) -> np.ndarray:
    """Per-cell sum of daily values over [start, end]."""
    sel = (times >= start) & (times <= end)
    return np.nansum(x[sel], axis=0)
