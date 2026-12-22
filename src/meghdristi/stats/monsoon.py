"""RQ2: which parts of India share a monsoon, and what do ENSO and the Indian Ocean Dipole explain of it?

Regions: k-means on each cell's seasonal cycle, amount and variability of monsoon rain, and its loadings on the
leading EOFs of June-September (JJAS) totals. The number of regions is the one that is most stable when the years
are resampled, not the one that looks best.

Teleconnections: JJAS rainfall against JJAS Nino-3.4 and DMI, all series linearly detrended. Partial correlations
separate the two oceans. "Has the ENSO link weakened?" is asked twice: an early-minus-late difference with a bootstrap
interval, and a comparison of how much the 21-year running correlation moves with how much it would move by chance
if the true correlation never changed (Gershunov et al. 2001).

These are same-season relationships: they describe the monsoon, they do not forecast it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from meghdristi.stats import eda
from meghdristi.stats.trends import JJAS, benjamini_hochberg

YEARS = (1951, 2025)
MIN_JJAS_DAYS = 120  # of 122
MIN_YEAR_SHARE = 0.9
N_EOF = 5
K_RANGE = range(4, 11)
N_STABILITY = 30
N_BOOT = 2000
N_NULL = 5000
WINDOW = 21
SPLIT_YEAR = 1981  # "weakened since about 1980" (Krishna Kumar et al. 1999)
SEED = 0


# --- series ----------------------------------------------------------------------------------------------------------


def jjas_totals(rain: np.ndarray, dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(years, (year, cell) JJAS totals); NaN where the season has too many missing days."""
    years = np.unique(dates.year)
    out = np.full((len(years), rain.shape[1]), np.nan)
    in_season = np.isin(dates.month, JJAS)
    for i, y in enumerate(years):
        block = rain[in_season & (dates.year == y)]
        valid = np.isfinite(block)
        total = np.where(valid, block, 0.0).sum(axis=0, dtype=np.float64)
        out[i] = np.where(valid.sum(axis=0) >= MIN_JJAS_DAYS, total, np.nan)
    return years, out


def monthly_cycle(rain: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    """(12, cell) mean monthly rainfall in mm (mean daily rain times the length of the month)."""
    lengths = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
    out = np.full((12, rain.shape[1]), np.nan)
    for m in range(12):
        block = rain[dates.month == m + 1]
        valid = np.isfinite(block)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[m] = np.where(valid, block, 0.0).sum(axis=0, dtype=np.float64) / valid.sum(axis=0) * lengths[m]
    return out


def usable_cells(totals: np.ndarray) -> np.ndarray:
    return np.isfinite(totals).mean(axis=0) >= MIN_YEAR_SHARE


def standardise(totals: np.ndarray) -> np.ndarray:
    """Per-cell standardised anomalies; a missing year counts as an average one."""
    mean = np.nanmean(totals, axis=0)
    std = np.nanstd(totals, axis=0)
    return np.nan_to_num((totals - mean) / np.where(std > 0, std, 1.0))


def detrend(x: np.ndarray) -> np.ndarray:
    """Remove a straight-line trend from each column (or from a single series)."""
    t = np.arange(len(x), dtype=float)
    design = np.column_stack([np.ones_like(t), t])
    coef, *_ = np.linalg.lstsq(design, x, rcond=None)
    return x - design @ coef


# --- regions ---------------------------------------------------------------------------------------------------------


def region_features(cycle: np.ndarray, totals: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """(cell, feature) matrix weighing seasonal shape, amount and between-year co-variation equally."""
    annual = cycle.sum(axis=0)
    shape = (cycle / np.maximum(annual, 1.0)).T
    mean = np.nanmean(totals, axis=0)
    amount = np.column_stack([np.log(np.maximum(annual, 1.0)), np.nanstd(totals, axis=0) / np.maximum(mean, 1.0)])
    loadings = eda.eof(standardise(totals), lat, N_EOF)["patterns"].T
    blocks = []
    for block in (shape, amount, loadings):
        centred = block - block.mean(axis=0)
        scale = np.sqrt((centred**2).sum(axis=1).mean())  # one scale per block: its total variance becomes 1
        blocks.append(centred / scale)
    return np.hstack(blocks)


def cluster(features: np.ndarray, k: int, seed: int = SEED, n_init: int = 10) -> np.ndarray:
    """k-means (k-means++ starts), keeping the start with the smallest within-cluster sum of squares."""
    from scipy.cluster.vq import kmeans2

    rng = np.random.default_rng(seed)
    best, best_cost = None, np.inf
    for _ in range(n_init):
        centres, labels = kmeans2(features, k, iter=100, minit="++", rng=rng)
        cost = float(((features - centres[labels]) ** 2).sum())
        if cost < best_cost and len(np.unique(labels)) == k:
            best, best_cost = labels, cost
    if best is None:
        raise ValueError(f"k-means could not form {k} non-empty clusters")
    return best


def adjusted_rand(a: np.ndarray, b: np.ndarray) -> float:
    """Agreement of two labellings, 1 for the same partition and about 0 for unrelated ones."""
    _, ai = np.unique(a, return_inverse=True)
    _, bi = np.unique(b, return_inverse=True)
    table = np.zeros((ai.max() + 1, bi.max() + 1))
    np.add.at(table, (ai, bi), 1)

    def pairs(n):
        return (n * (n - 1) / 2).sum()

    together, rows, cols = pairs(table), pairs(table.sum(axis=1)), pairs(table.sum(axis=0))
    expected = rows * cols / (len(a) * (len(a) - 1) / 2)
    ceiling = (rows + cols) / 2
    return float((together - expected) / (ceiling - expected)) if ceiling != expected else 1.0


def silhouette(features: np.ndarray, labels: np.ndarray, sample: int = 2000, seed: int = SEED) -> float:
    """Mean silhouette width over a random sample of the points."""
    from scipy.spatial.distance import cdist

    rng = np.random.default_rng(seed)
    pick = rng.choice(len(features), min(sample, len(features)), replace=False)
    x, y = features[pick], labels[pick]
    dist = cdist(x, x)
    groups = np.unique(y)
    sums = np.column_stack([dist[:, y == g].sum(axis=1) for g in groups])
    sizes = np.array([(y == g).sum() for g in groups], dtype=float)
    own = np.searchsorted(groups, y)
    rows = np.arange(len(x))
    within = sums[rows, own] / np.maximum(sizes[own] - 1, 1)
    other = sums / sizes
    other[rows, own] = np.inf
    nearest = other.min(axis=1)
    return float(np.mean((nearest - within) / np.maximum(within, nearest)))


def choose_regions(cycle: np.ndarray, totals: np.ndarray, lat: np.ndarray, n_resamples: int = N_STABILITY) -> dict:
    """Cluster for every k; keep the k whose labels change least when the years are resampled."""
    rng = np.random.default_rng(SEED)
    base = region_features(cycle, totals, lat)
    resampled = [
        region_features(cycle, totals[rng.integers(0, len(totals), len(totals))], lat) for _ in range(n_resamples)
    ]
    rows, labels = [], {}
    for k in K_RANGE:
        labels[k] = cluster(base, k)
        ari = [adjusted_rand(labels[k], cluster(f, k)) for f in resampled]
        rows.append(
            {
                "k": k,
                "stability": float(np.mean(ari)),
                "silhouette": silhouette(base, labels[k]),
            }
        )
    scores = pd.DataFrame(rows)
    best = int(scores.loc[scores["stability"].idxmax(), "k"])
    return {"k": best, "labels": order_by_latitude(labels[best], lat), "scores": scores}


def order_by_latitude(labels: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Renumber clusters from north to south, so region 1 is always the northernmost."""
    order = sorted(np.unique(labels), key=lambda c: -lat[labels == c].mean())
    remap = {old: new for new, old in enumerate(order)}
    return np.array([remap[c] for c in labels])


def area_mean(totals: np.ndarray, lat: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Cos-latitude weighted mean of the cells in `mask`, per year, skipping missing values."""
    block = totals[:, mask]
    w = np.cos(np.radians(lat[mask]))[None, :] * np.isfinite(block)
    return (np.where(w > 0, block, 0.0) * w).sum(axis=1) / w.sum(axis=1)


# --- teleconnections -------------------------------------------------------------------------------------------------


def jjas_index(monthly: pd.Series, years: np.ndarray) -> np.ndarray:
    """June-September mean of a monthly index; NaN for a year without all four months."""
    season = monthly[monthly.index.month.isin(JJAS)].dropna()
    grouped = season.groupby(season.index.year)
    mean = grouped.mean().where(grouped.count() == 4)
    return mean.reindex(years).to_numpy(dtype=float)


def corr(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Pearson correlation of each column of `y` with the series `x`."""
    y = y - y.mean(axis=0)
    x = x - x.mean()
    denom = np.sqrt((y**2).sum(axis=0) * (x**2).sum())
    with np.errstate(invalid="ignore", divide="ignore"):
        return (x @ y) / denom


def partial_corr(y: np.ndarray, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Correlation of `y` (columns) with `x` after the part linearly explained by `z` is removed from both."""
    ryx, ryz, rxz = corr(y, x), corr(y, z), corr(x, z)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (ryx - ryz * rxz) / np.sqrt((1 - ryz**2) * (1 - rxz**2))


def r_squared(y: np.ndarray, *predictors: np.ndarray) -> float:
    design = np.column_stack([np.ones(len(y)), *predictors])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    resid = y - design @ coef
    return float(1 - (resid**2).sum() / ((y - y.mean()) ** 2).sum())


def adjusted_r2(r2: float, n: int, p: int) -> float:
    return 1 - (1 - r2) * (n - 1) / (n - p - 1)


def corr_pvalue(r: np.ndarray, n: int, n_controls: int = 0) -> np.ndarray:
    from scipy import stats

    df = n - 2 - n_controls
    t = r * np.sqrt(df / np.maximum(1 - r**2, 1e-12))
    return 2 * stats.t.sf(np.abs(t), df)


def bootstrap_interval(stat, n: int, n_boot: int = N_BOOT, level: float = 0.95, seed: int = SEED) -> tuple:
    """Percentile interval of `stat(row_indices)` over resampled years."""
    rng = np.random.default_rng(seed)
    values = np.array([stat(rng.integers(0, n, n)) for _ in range(n_boot)])
    lo, hi = np.percentile(values, [50 * (1 - level), 50 * (1 + level)])
    return float(lo), float(hi)


def series_summary(y: np.ndarray, nino: np.ndarray, dmi: np.ndarray, n_boot: int = N_BOOT) -> dict:
    """Correlations and explained variance for one detrended rainfall series."""
    n = len(y)
    r2 = r_squared(y, nino, dmi)
    return {
        "r_nino": float(corr(y, nino)),
        "r_dmi": float(corr(y, dmi)),
        "partial_nino": float(partial_corr(y, nino, dmi)),
        "partial_nino_ci": bootstrap_interval(lambda i: partial_corr(y[i], nino[i], dmi[i]), n, n_boot),
        "partial_dmi": float(partial_corr(y, dmi, nino)),
        "partial_dmi_ci": bootstrap_interval(lambda i: partial_corr(y[i], dmi[i], nino[i]), n, n_boot),
        "r2_nino": r_squared(y, nino),
        "r2_both": r2,
        "r2_both_adj": adjusted_r2(r2, n, 2),
        "r2_both_ci": bootstrap_interval(lambda i: r_squared(y[i], nino[i], dmi[i]), n, n_boot),
    }


def rolling_corr(y: np.ndarray, x: np.ndarray, window: int = WINDOW) -> np.ndarray:
    """Correlation in each run of `window` consecutive years."""
    return np.array([corr(y[i : i + window], x[i : i + window]) for i in range(len(y) - window + 1)])


def rolling_interval(y: np.ndarray, x: np.ndarray, window: int = WINDOW, n_boot: int = 1000) -> np.ndarray:
    """(window, 2) bootstrap 95% interval of each running correlation."""
    out = []
    for i in range(len(y) - window + 1):
        a, b = y[i : i + window], x[i : i + window]
        out.append(bootstrap_interval(lambda j, a=a, b=b: corr(a[j], b[j]), window, n_boot, seed=SEED + i))
    return np.array(out)


def chance_of_swing(y: np.ndarray, x: np.ndarray, window: int = WINDOW, n_null: int = N_NULL) -> dict:
    """How often would a constant correlation produce running correlations that vary this much?"""
    r = float(corr(y, x))
    observed = rolling_corr(y, x, window)
    rng = np.random.default_rng(SEED)
    n = len(y)
    stats = np.empty((n_null, 2))
    for i in range(n_null):
        a = rng.standard_normal(n)
        b = r * a + np.sqrt(1 - r**2) * rng.standard_normal(n)
        running = rolling_corr(b, a, window)
        stats[i] = running.std(), np.ptp(running)
    return {
        "std": float(observed.std()),
        "range": float(np.ptp(observed)),
        "min": float(observed.min()),
        "max": float(observed.max()),
        "p_std": float((stats[:, 0] >= observed.std()).mean()),
        "p_range": float((stats[:, 1] >= np.ptp(observed)).mean()),
    }


def period_change(
    y: np.ndarray, x: np.ndarray, years: np.ndarray, split: int = SPLIT_YEAR, n_boot: int = N_BOOT
) -> dict:
    """Correlation before and from `split`, and a bootstrap interval for the difference."""
    early, late = years < split, years >= split
    ya, xa, yb, xb = y[early], x[early], y[late], x[late]
    rng = np.random.default_rng(SEED)
    diff = []
    for _ in range(n_boot):
        i = rng.integers(0, len(ya), len(ya))
        j = rng.integers(0, len(yb), len(yb))
        diff.append(float(corr(yb[j], xb[j]) - corr(ya[i], xa[i])))
    lo, hi = np.percentile(diff, [2.5, 97.5])
    return {
        "early": float(corr(ya, xa)),
        "late": float(corr(yb, xb)),
        "diff": float(corr(yb, xb) - corr(ya, xa)),
        "diff_ci": (float(lo), float(hi)),
    }


def correlation_maps(totals: np.ndarray, nino: np.ndarray, dmi: np.ndarray) -> dict[str, np.ndarray]:
    """Per-cell partial correlations and the cells that survive false-discovery control."""
    y = detrend(np.where(np.isfinite(totals), totals, np.nanmean(totals, axis=0)))
    n = len(y)
    out = {}
    for name, x, z in (("nino", nino, dmi), ("dmi", dmi, nino)):
        r = partial_corr(y, x, z)
        out[name] = r
        out[f"{name}_significant"] = benjamini_hochberg(corr_pvalue(r, n, 1))
    return out
