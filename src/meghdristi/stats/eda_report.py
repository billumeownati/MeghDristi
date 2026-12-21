"""Run the IMD exploratory analysis and write reports/eda_imd.md with its figures."""

# ruff: noqa: E501  (prose lines of the generated markdown)

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import data_dir, project_root
from meghdristi.data.cube import open_cube
from meghdristi.stats import eda

log = logging.getLogger(__name__)

STATES_SHOWN = ["Kerala", "Tamil Nadu", "Maharashtra", "Rajasthan", "Punjab", "West Bengal", "Meghalaya", "Assam"]
MONTHS = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
# Event windows are chosen here for a first look, not taken from an official definition.
EVENTS = [
    ("Kerala floods, August 2018", "rain", ["Kerala"], "2018-08-01", "2018-08-20"),
    ("Assam and Meghalaya floods, June 2022", "rain", ["Assam", "Meghalaya"], "2022-06-10", "2022-06-20"),
    ("Cyclone Remal, May 2024", "rain", ["West Bengal"], "2024-05-26", "2024-05-28"),
]
HEAT_STATES = ["Rajasthan", "Delhi", "Haryana", "Punjab", "Uttar Pradesh"]


def state_names(cells: eda.Cells) -> pd.Series:
    import geopandas as gpd

    from meghdristi.db.geography import assign_polygon_id, load_states

    states = load_states()
    points = gpd.GeoDataFrame(geometry=gpd.points_from_xy(cells.lon, cells.lat), crs=4326)
    sid = assign_polygon_id(points, states, "state_id")
    names = states.set_index("state_id")["name"]
    out = sid.map(names)
    out.attrs["states"] = states
    return out


def run_eda() -> dict:
    cube = open_cube("imd")
    cells = eda.Cells(cube)
    b0, b1 = eda.baseline_years()
    res: dict = {"cells": cells, "baseline": (b0, b1)}
    states = state_names(cells)
    res["state"] = states
    res["state_geoms"] = states.attrs["states"]

    log.info("loading rain and temperature %d-2025", b0)
    t, rain = eda.load(cube, "rain", (b0, 2025), cells)
    _, tmax = eda.load(cube, "tmax", (b0, 2025), cells)
    _, tmin = eda.load(cube, "tmin", (b0, 2025), cells)
    base = (t.year >= b0) & (t.year <= b1)
    tb = t[base]
    n_years = b1 - b0 + 1

    rs = eda.rain_statistics(rain[base], tb)
    ts = eda.temperature_statistics(tmax[base], tmin[base], tb)
    clim = pd.concat([rs, ts], axis=1)
    clim.insert(0, "cell_id", np.arange(cells.n))
    clim.insert(1, "lat", cells.lat)
    clim.insert(2, "lon", cells.lon)
    clim["state"] = states.to_numpy()
    res["clim"] = clim

    # Monthly cycles by state.
    m_rain = eda.month_means(rain[base], tb, total=True, n_years=n_years)
    m_tmax = eda.month_means(tmax[base], tb)
    m_tmin = eda.month_means(tmin[base], tb)
    rows = []
    for name in sorted(states.dropna().unique()):
        sel = (states == name).to_numpy()
        for m in range(12):
            rows.append(
                {
                    "state": name,
                    "month": m + 1,
                    "rain_mm": float(np.nanmean(m_rain[m, sel])),
                    "tmax": float(np.nanmean(m_tmax[m, sel])) if np.isfinite(m_tmax[m, sel]).any() else np.nan,
                    "tmin": float(np.nanmean(m_tmin[m, sel])) if np.isfinite(m_tmin[m, sel]).any() else np.nan,
                }
            )
    res["cycles"] = pd.DataFrame(rows)

    # Sample cells for the distribution figure: one wet, one monsoon-core, one dry.
    wet_cells = {
        "Cherrapunji area": int(np.argmin(np.abs(cells.lat - 25.25) + np.abs(cells.lon - 91.25))),
        "Mumbai area": int(np.argmin(np.abs(cells.lat - 19.0) + np.abs(cells.lon - 73.0))),
        "Jaisalmer area": int(np.argmin(np.abs(cells.lat - 26.75) + np.abs(cells.lon - 70.75))),
    }
    res["samples"] = {k: rain[base][:, v] for k, v in wet_cells.items()}
    res["sample_ids"] = wet_cells

    # Autocorrelation: daily anomalies from a smoothed day-of-year climatology.
    idx_b = eda.doy_index(tb)
    clim_r = eda.daily_climatology(rain[base], idx_b, harmonics=4, floor_zero=True)
    clim_x = eda.daily_climatology(tmax[base], idx_b, harmonics=3)
    clim_n = eda.daily_climatology(tmin[base], idx_b, harmonics=3)
    a_rain = eda.anomalies(rain[base], idx_b, clim_r)
    a_tmax = eda.anomalies(tmax[base], idx_b, clim_x)
    a_tmin = eda.anomalies(tmin[base], idx_b, clim_n)
    jjas = np.isin(tb.month, eda.JJAS)
    acf = {
        "rain (JJAS)": eda.lagged_acf(a_rain, 10, season=jjas),
        "tmax": eda.lagged_acf(a_tmax, 10),
        "tmin": eda.lagged_acf(a_tmin, 10),
    }
    res["acf"] = {
        k: (np.nanmedian(v, axis=1), np.nanpercentile(v, 25, axis=1), np.nanpercentile(v, 75, axis=1))
        for k, v in acf.items()
    }

    rng = np.random.default_rng(0)
    pick = np.sort(rng.choice(cells.n, size=1200, replace=False))
    native = np.flatnonzero(cells.native_1deg & np.isfinite(a_tmax).any(0))
    curves = {
        "rain (JJAS anomalies)": eda.correlation_by_distance(a_rain[jjas][:, pick], cells.lat[pick], cells.lon[pick]),
        "tmax (native 1 degree nodes)": eda.correlation_by_distance(
            a_tmax[:, native], cells.lat[native], cells.lon[native]
        ),
        "tmin (native 1 degree nodes)": eda.correlation_by_distance(
            a_tmin[:, native], cells.lat[native], cells.lon[native]
        ),
    }
    res["distance_curves"] = curves
    res["efold"] = {k: eda.efolding_km(v) for k, v in curves.items()}
    res["n_native"] = int(native.size)

    # EOF of JJAS pentad rainfall anomalies over the whole record.
    t_full, rain_full = eda.load(cube, "rain", (1951, 2025), cells)
    pent, years = eda.pentad_anomalies(rain_full, t_full)
    res["eof"] = eda.eof(pent, cells.lat, 3)
    res["eof_years"] = (int(years[0]), int(years[-1]), pent.shape[0])

    # Zero-filled gaps: a whole year with exactly 0 mm cannot be real for these cells, so it marks missing input.
    annual = pd.DataFrame(np.nan_to_num(rain_full)).groupby(t_full.year).sum()
    zero = annual == 0
    clim["zero_rain_years"] = zero.sum(axis=0).to_numpy()
    res["zero_by_year"] = zero.sum(axis=1)
    res["always_zero_cells"] = clim.loc[clim.zero_rain_years >= 70, ["cell_id", "lat", "lon", "state"]]
    del rain_full

    # Case studies (rain event windows and the 2024 heat).
    cases = []
    for title, _, names, start, end in EVENTS:
        sel = states.isin(names).to_numpy()
        tot = eda.window_total(rain, t, start, end)[sel]
        ref = []
        for y in range(b0, b1 + 1):
            ref.append(eda.window_total(rain, t, f"{y}{start[4:]}", f"{y}{end[4:]}")[sel])
        ref_mean = np.mean(ref, axis=0)
        peak_day = float(np.nanmax(rain[(t >= start) & (t <= end)][:, sel]))
        cases.append(
            {
                "event": title,
                "window": f"{start} to {end}",
                "cells": int(sel.sum()),
                "mean_total_mm": float(tot.mean()),
                "normal_mm": float(ref_mean.mean()),
                "ratio": float(tot.mean() / ref_mean.mean()),
                "max_cell_total_mm": float(tot.max()),
                "max_day_mm": peak_day,
            }
        )
    res["cases"] = pd.DataFrame(cases)
    heat = states.isin(HEAT_STATES).to_numpy() & np.isfinite(tmax[:, :]).any(0)
    hw = (t >= "2024-05-15") & (t <= "2024-06-20")
    ref_days = []
    for y in range(b0, b1 + 1):
        s = (t >= f"{y}-05-15") & (t <= f"{y}-06-20")
        ref_days.append(np.nanmean(tmax[s][:, heat]))
    res["heat"] = {
        "cells": int(heat.sum()),
        "mean_tmax_2024": float(np.nanmean(tmax[hw][:, heat])),
        "mean_tmax_normal": float(np.mean(ref_days)),
        "days_ge45_area_max": int((np.nanmax(tmax[hw][:, heat], axis=1) >= 45).sum()),
        "peak_tmax": float(np.nanmax(tmax[hw][:, heat])),
        "window": "2024-05-15 to 2024-06-20",
        "states": HEAT_STATES,
    }
    return res


# --- figures ---------------------------------------------------------------------------------------------------------


def _map(ax, cells: eda.Cells, values, states, title, cmap, vmin=None, vmax=None, label=""):
    grid = cells.to_grid(np.asarray(values, dtype="float32"))
    ext = [cells.lon_axis[0] - 0.125, cells.lon_axis[-1] + 0.125, cells.lat_axis[0] - 0.125, cells.lat_axis[-1] + 0.125]
    im = ax.imshow(grid, origin="lower", extent=ext, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
    states.boundary.plot(ax=ax, linewidth=0.3, color="#333")
    ax.set(title=title, xlim=(66.5, 98.5), ylim=(6.5, 37.5), xticks=[], yticks=[], xlabel="", ylabel="")
    cb = ax.figure.colorbar(im, ax=ax, shrink=0.75, pad=0.01)
    cb.set_label(label, fontsize=8)
    cb.ax.tick_params(labelsize=8)


def write_figures(res: dict, outdir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy import stats

    cells, clim, geoms = res["cells"], res["clim"], res["state_geoms"]
    paths: list[Path] = []

    fig, ax = plt.subplots(2, 2, figsize=(11, 11), constrained_layout=True)
    _map(ax[0, 0], cells, clim.rain_annual_mm, geoms, "Annual rainfall", "YlGnBu", 0, 3000, "mm/year")
    _map(
        ax[0, 1],
        cells,
        clim.jjas_share * 100,
        geoms,
        "Share of annual rain falling June-September",
        "viridis",
        0,
        100,
        "%",
    )
    _map(ax[1, 0], cells, clim.wet_day_freq * 100, geoms, "Wet days (>= 1 mm)", "PuBuGn", 0, 80, "% of days")
    _map(ax[1, 1], cells, clim.sdii_mm, geoms, "Rain per wet day", "magma_r", 3, 25, "mm/wet day")
    fig.suptitle(f"IMD rainfall climatology {res['baseline'][0]}-{res['baseline'][1]}", fontsize=13)
    paths.append(_save(fig, outdir / "eda_imd_rain.png"))

    fig, ax = plt.subplots(2, 2, figsize=(11, 11), constrained_layout=True)
    _map(
        ax[0, 0],
        cells,
        clim.tmax_mean,
        geoms,
        "Mean daily maximum temperature (1 degree product)",
        "inferno",
        10,
        40,
        "C",
    )
    _map(
        ax[0, 1],
        cells,
        clim.tmin_mean,
        geoms,
        "Mean daily minimum temperature (1 degree product)",
        "viridis",
        -5,
        28,
        "C",
    )
    _map(
        ax[1, 0],
        cells,
        clim.tmax_hottest_month.where(clim.tmax_hottest_month > 0),
        geoms,
        "Month with the highest mean tmax",
        "twilight",
        1,
        12,
        "month",
    )
    _map(ax[1, 1], cells, clim.dtr_mean, geoms, "Mean daily temperature range", "cividis", 4, 18, "C")
    fig.suptitle("IMD temperature climatology (native 1 degree, shown on 0.25 degree cells)", fontsize=13)
    paths.append(_save(fig, outdir / "eda_imd_temperature.png"))

    cyc = res["cycles"]
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2), constrained_layout=True)
    for name in STATES_SHOWN:
        d = cyc[cyc.state == name].sort_values("month")
        for a, col in zip(ax, ("rain_mm", "tmax", "tmin"), strict=True):
            a.plot(d.month, d[col], marker="o", ms=3, lw=1.3, label=name)
    for a, ttl, yl in zip(ax, ("Rainfall", "Mean tmax", "Mean tmin"), ("mm per month", "C", "C"), strict=True):
        a.set(title=ttl, ylabel=yl, xticks=range(1, 13), xticklabels=MONTHS)
        a.grid(alpha=0.25)
    ax[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Annual cycle by state (state mean of cells)", fontsize=13)
    paths.append(_save(fig, outdir / "eda_imd_cycles.png"))

    fig, ax = plt.subplots(1, 4, figsize=(17, 4.2), constrained_layout=True)
    for a, (name, series) in zip(ax[:3], res["samples"].items(), strict=True):
        w = series[np.isfinite(series) & (series >= eda.WET_MM)]
        shape, scale = eda.gamma_shape_scale(w[:, None])
        bins = np.linspace(0, np.percentile(w, 99.9), 50)
        a.hist(w, bins=bins, density=True, color="#9ecae1", label="IMD wet days")
        xs = np.linspace(0.5, bins[-1], 200)
        a.plot(
            xs, stats.gamma.pdf(xs, shape[0], scale=scale[0]), color="#d62728", label=f"gamma (shape {shape[0]:.2f})"
        )
        a.set(yscale="log", title=f"{name}: wet-day amounts", xlabel="mm/day", ylabel="density")
        a.legend(frameon=False, fontsize=8)
    _map(
        ax[3],
        cells,
        np.log2(clim.tail_ratio_p99),
        geoms,
        "99th percentile: observed / gamma (log2)",
        "RdBu_r",
        -1,
        1,
        "log2 ratio",
    )
    paths.append(_save(fig, outdir / "eda_imd_distribution.png"))

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), constrained_layout=True)
    lags = np.arange(1, 11)
    for name, (med, lo, hi) in res["acf"].items():
        ax[0].plot(lags, med, marker="o", ms=3, label=name)
        ax[0].fill_between(lags, lo, hi, alpha=0.15)
    ax[0].set(title="Autocorrelation of daily anomalies (median and IQR over cells)", xlabel="lag (days)", ylim=(0, 1))
    ax[0].legend(frameon=False)
    for name, curve in res["distance_curves"].items():
        ax[1].plot(curve.index, curve["corr"], marker="o", ms=3, label=f"{name}: e-fold {res['efold'][name]:.0f} km")
    ax[1].axhline(1 / np.e, color="#888", ls="--", lw=0.8)
    ax[1].set(title="Correlation of daily anomalies against distance", xlabel="distance (km)", ylim=(-0.1, 1))
    ax[1].legend(frameon=False, fontsize=8)
    paths.append(_save(fig, outdir / "eda_imd_autocorrelation.png"))

    e = res["eof"]
    fig, ax = plt.subplots(1, 3, figsize=(15, 5.2), constrained_layout=True)
    for k in range(3):
        lim = np.nanpercentile(np.abs(e["patterns"][k]), 98)
        _map(
            ax[k],
            cells,
            e["patterns"][k],
            geoms,
            f"EOF {k + 1}: {e['explained'][k] * 100:.1f}% of variance",
            "RdBu",
            -lim,
            lim,
            "mm/pentad per unit PC",
        )
    fig.suptitle("Leading modes of June-September pentad rainfall anomalies, 1951-2025", fontsize=13)
    paths.append(_save(fig, outdir / "eda_imd_eof.png"))
    return paths


def _save(fig, path: Path) -> Path:
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


# --- markdown --------------------------------------------------------------------------------------------------------


def _table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def _row(name: str, values: pd.Series, digits: int) -> list[str]:
    lo, mid, hi = (float(np.nanpercentile(values, p)) for p in (0, 50, 100))
    return [name, f"{lo:.{digits}f}", f"{mid:.{digits}f}", f"{hi:.{digits}f}"]


def build_report(res: dict) -> str:
    clim, b = res["clim"], res["baseline"]
    n = len(clim)
    q = lambda s, p: float(np.nanpercentile(s, p))  # noqa: E731
    lines = [
        f"# IMD exploratory analysis, pass 1 (baseline {b[0]}-{b[1]})",
        "",
        f"Cells: {n} land cells on the 0.25 degree grid. Rain is 0.25 degree native; tmax and tmin are a **1 degree** "
        "product shown on the finer grid, and are least reliable in the mountains (see docs/DATA_CUBES.md).",
        "",
        "## Rainfall climatology",
        "",
        _table(
            ["quantity", "min", "median", "max"],
            [
                _row("annual rainfall (mm)", clim.rain_annual_mm, 0),
                _row("June-September share (%)", clim.jjas_share * 100, 0),
                _row("wet-day frequency (%)", clim.wet_day_freq * 100, 0),
                _row("rain per wet day (mm)", clim.sdii_mm, 1),
                _row("rain on days above the 95th wet-day percentile (% of total)", clim.r95_share * 100, 0),
            ],
        ),
        "",
        "![rain](eda_imd_rain.png)",
        "",
        "## Zero-filled rainfall (data gap marker)",
        "",
        f"A whole calendar year with exactly 0 mm cannot be real rain for these cells, so it marks missing input that the "
        f"grid fills with zero. {int((clim.zero_rain_years > 0).sum())} cells have at least one such year "
        f"({int(clim.zero_rain_years.sum())} cell-years in 1951-2025). The worst years are "
        + ", ".join(f"{y} ({n} cells)" for y, n in res["zero_by_year"].sort_values(ascending=False).head(5).items())
        + f". {len(res['always_zero_cells'])} cells are zero in at least 70 of 75 years "
        "(Tripura, West Bengal and Arunachal Pradesh border cells); they are in the land mask only because they hold "
        "rain in one year. Column `zero_rain_years` in `data/interim/eda/imd_cell_climatology.parquet`.",
        "",
        "## Temperature climatology",
        "",
        "![temperature](eda_imd_temperature.png)",
        "",
        "## Annual cycle by state",
        "",
        "![cycles](eda_imd_cycles.png)",
        "",
        "All states: `data/interim/eda/imd_state_cycles.csv`.",
        "",
        "## Rainfall distribution",
        "",
        f"Wet-day amounts are fitted with a gamma distribution per cell (Thom's closed-form maximum likelihood). The median "
        f"shape is {q(clim.gamma_shape, 50):.2f} (range {q(clim.gamma_shape, 2):.2f} to {q(clim.gamma_shape, 98):.2f}, 2nd to 98th percentile). "
        f"The observed 99th percentile of wet-day rain is a median of {q(clim.tail_ratio_p99, 50):.2f} times the gamma value, "
        f"and exceeds it in {float((clim.tail_ratio_p99 > 1).mean() * 100):.0f}% of cells.",
        "",
        "![distribution](eda_imd_distribution.png)",
        "",
        "## Autocorrelation",
        "",
        _table(
            ["variable", "lag 1", "lag 2", "lag 3", "lag 5", "lag 10"],
            [[k] + [f"{v[0][i]:.2f}" for i in (0, 1, 2, 4, 9)] for k, v in res["acf"].items()],
        ),
        "",
        _table(
            ["variable", "correlation falls below 1/e at (km)"],
            [[k, "never" if np.isnan(v) else f"{v:.0f}"] for k, v in res["efold"].items()],
        ),
        "",
        f"Temperature correlations use only the {res['n_native']} native 1 degree nodes, because neighbouring 0.25 degree "
        "cells copy the same value. Rain uses 1,200 randomly chosen cells.",
        "",
        "![autocorrelation](eda_imd_autocorrelation.png)",
        "",
        "## Leading modes of monsoon rainfall variability",
        "",
        f"EOFs of June-September rainfall summed in 24 pentads per year ({res['eof_years'][0]}-{res['eof_years'][1]}, "
        f"{res['eof_years'][2]} samples), sqrt(cos lat) weighted.",
        "",
        _table(
            ["mode", "variance explained (%)"],
            [[str(k + 1), f"{res['eof']['explained'][k] * 100:.1f}"] for k in range(3)],
        ),
        "",
        "![eof](eda_imd_eof.png)",
        "",
        "## Case studies",
        "",
        "Windows are my choice for a first look. 'Normal' is the same dates averaged over the baseline years.",
        "",
        _table(
            [
                "event",
                "window",
                "cells",
                "mean total (mm)",
                "normal (mm)",
                "ratio",
                "wettest cell (mm)",
                "wettest day (mm)",
            ],
            [
                [
                    r.event,
                    r.window,
                    str(r.cells),
                    f"{r.mean_total_mm:.0f}",
                    f"{r.normal_mm:.0f}",
                    f"{r.ratio:.1f}",
                    f"{r.max_cell_total_mm:.0f}",
                    f"{r.max_day_mm:.0f}",
                ]
                for r in res["cases"].itertuples()
            ],
        ),
        "",
        f"North India heat, {res['heat']['window']} ({', '.join(res['heat']['states'])}; {res['heat']['cells']} cells, 1 degree "
        f"product): mean tmax {res['heat']['mean_tmax_2024']:.1f} C against a normal of {res['heat']['mean_tmax_normal']:.1f} C, "
        f"peak {res['heat']['peak_tmax']:.1f} C, and {res['heat']['days_ge45_area_max']} days on which some cell reached 45 C.",
    ]
    return "\n".join(lines) + "\n"


def write_report(res: dict) -> Path:
    root = project_root() / "reports"
    root.mkdir(parents=True, exist_ok=True)
    write_figures(res, root)
    out_dir = data_dir("interim") / "eda"
    out_dir.mkdir(parents=True, exist_ok=True)
    res["clim"].to_parquet(out_dir / "imd_cell_climatology.parquet", index=False)
    res["cycles"].to_csv(out_dir / "imd_state_cycles.csv", index=False)
    text = build_report(res)
    notes = root / "eda_imd_notes.md"
    if notes.exists():
        text += "\n" + notes.read_text(encoding="utf-8")
    path = root / "eda_imd.md"
    path.write_text(text, encoding="utf-8")
    return path
