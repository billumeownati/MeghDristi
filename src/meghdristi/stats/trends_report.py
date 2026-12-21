# ruff: noqa: E501  (long table rows in the Markdown writer)
"""Runs the RQ1 trend analysis on the IMD cube and writes `reports/trends_imd.md`, its figures and CSVs."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import project_root
from meghdristi.data.cube import open_cube
from meghdristi.models.truth import load_truth
from meghdristi.stats import eda
from meghdristi.stats import trends as T
from meghdristi.stats.eda_report import _map, _save, _table, state_names

log = logging.getLogger(__name__)

MAP_INDICES = {
    "prcptot": ("Annual rainfall", "mm per decade"),
    "jjas_total": ("Monsoon (JJAS) rainfall", "mm per decade"),
    "rx1day": ("Wettest day of the year", "mm per decade"),
    "r95_days": ("Days above the 95th percentile", "days per decade"),
    "r99_days": ("Days above the 99th percentile", "days per decade"),
    "sdii": ("Rain per wet day", "mm/day per decade"),
}
LABEL = {
    "prcptot": "annual total", "jjas_total": "JJAS total", "r1mm": "wet days (>= 1 mm)", "sdii": "rain per wet day",
    "rx1day": "wettest day", "r95_days": "days > P95", "r99_days": "days > P99",
    "days_ge100_total": "days >= 100 mm (summed over cells)", "days_ge150_total": "days >= 150 mm (summed over cells)",
}  # fmt: skip


def run_trends() -> dict:
    tr = load_truth(start="1951-01-01", variables=("rain", "tmax", "tmin"))
    cube = open_cube("imd")
    cells = eda.Cells(cube)
    lat, lon = tr.cells["lat"].to_numpy(), tr.cells["lon"].to_numpy()
    if not (np.allclose(cells.lat, lat) and np.allclose(cells.lon, lon)):
        raise RuntimeError("cube cells and static features disagree")
    res: dict = {"cells": cells, "lat": lat, "lon": lon, "states": state_names(cells).attrs["states"]}

    ann = T.annual_rain_indices(tr.data["rain"], tr.dates)
    res["ann"] = ann
    res["maps"], res["map_summary"] = {}, {}
    for name in T.RAIN_INDICES:
        m = T.trend_map(ann.idx[name], ann.years)
        res["maps"][name], res["map_summary"][name] = m, T.summarise_map(m)
        log.info("%s: %s", name, res["map_summary"][name])
    res["regions"] = T.region_trends(ann, lat, lon)
    res["roxy"] = T.roxy_comparison(ann, lat, lon)
    rl = []
    for name, box in T.REGIONS.items():
        r = T.return_level_change(ann.idx["rx1day"], ann.years, T.region_mask(lat, lon, box))
        rl.append({"region": name, **r})
        log.info("return level %s: %s", name, r)
    res["return_levels"] = pd.DataFrame(rl)

    node = T.native_nodes(lat, lon) & (tr.cells["elev_mean"].to_numpy() < T.MOUNTAIN_M)
    res["temp_nodes"] = node
    res["temp"] = {}
    for var in ("tmax", "tmin"):
        years, ann_t = T.annual_mean(tr.data[var][:, node], tr.dates)
        m = T.trend_map(ann_t, years)
        series = np.nanmean(ann_t, axis=1)
        brk = T.homogeneity.pettitt(series)
        res["temp"][var] = {
            "years": years, "series": series, "map": m, "summary": T.summarise_map(m),
            "india": T.trend_series(series, years),
            "pettitt": (int(years[brk.index] + 1), brk.p, brk.shift) if brk and brk.p < 0.05 else None,
            "after_1980": T.trend_series(series[years >= 1980], years[years >= 1980], min_years=30),
        }  # fmt: skip
    return res


def write_figures(res: dict, out: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cells, geoms = res["cells"], res["states"]
    paths = []

    fig, ax = plt.subplots(2, 3, figsize=(16, 11), constrained_layout=True)
    for a, (name, (title, unit)) in zip(ax.ravel(), MAP_INDICES.items(), strict=True):
        m = res["maps"][name]
        v = m["slope_decade"].to_numpy()
        lim = float(np.nanpercentile(np.abs(v), 98)) or 1.0
        _map(a, cells, v, geoms, title, "RdBu", -lim, lim, unit)
        sig = m["fdr_sig"].to_numpy()
        a.scatter(cells.lon[sig], cells.lat[sig], s=3.5, c="k", marker=".", linewidths=0)
        a.set_title(
            f"{title}\n{m['fdr_sig'].sum()} of {m['p'].notna().sum()} cells significant after FDR (dots)", fontsize=10
        )
    paths.append(_save(fig, out / "trends_imd_rain_maps.png"))

    fig, ax = plt.subplots(2, 3, figsize=(16, 8), constrained_layout=True)
    ann = res["ann"]
    for a, (name, box) in zip(ax.ravel(), T.REGIONS.items(), strict=True):
        x = T.region_series(ann, T.region_mask(res["lat"], res["lon"], box))["r99_days"]
        a.plot(ann.years, x, color="#999", lw=0.8)
        a.plot(ann.years, pd.Series(x).rolling(11, center=True, min_periods=6).mean(), color="#b2182b", lw=2)
        t = T.trend_series(x, ann.years)
        a.set(
            title=f"{name}\nSen {t['slope_decade']:+.3f} days/decade, p {_p(t['p'])}",
            ylabel="days above P99 per cell-year",
        )
    paths.append(_save(fig, out / "trends_imd_regions.png"))

    fig, ax = plt.subplots(1, 3, figsize=(17, 6), constrained_layout=True)
    node = res["temp_nodes"]
    sub = eda.Cells.__new__(eda.Cells)
    sub.__dict__.update(cells.__dict__)
    for a, var in zip(ax[:2], ("tmax", "tmin"), strict=True):
        m = res["temp"][var]["map"]
        full = np.full(cells.n, np.nan)
        full[node] = m["slope_decade"].to_numpy()
        _map(
            a,
            cells,
            full,
            geoms,
            f"{'Max' if var == 'tmax' else 'Min'} temperature",
            "RdBu_r",
            -0.4,
            0.4,
            "deg C per decade",
        )
        sig = np.zeros(cells.n, bool)
        sig[node] = m["fdr_sig"].to_numpy()
        a.scatter(cells.lon[sig], cells.lat[sig], s=14, c="k", marker=".", linewidths=0)
    for var, col in (("tmax", "#d6604d"), ("tmin", "#4393c3")):
        d = res["temp"][var]
        ax[2].plot(d["years"], d["series"] - np.nanmean(d["series"][:30]), color=col, label=var)
    ax[2].set(title="India below 1000 m, annual mean (anomaly vs 1951-1980)", ylabel="deg C")
    ax[2].legend()
    paths.append(_save(fig, out / "trends_imd_temperature.png"))
    return paths


def _p(x: float) -> str:
    return "< 0.001" if x < 0.001 else f"{x:.3f}"


def build_report(res: dict) -> str:
    ann = res["ann"]
    first, last = int(ann.years[0]), int(ann.years[-1])
    md = [
        "# RQ1: trends in rainfall extremes and temperature, IMD 1951-2025\n",
        "Generated by `meghdristi eda trends`. Interpretation and caveats: `reports/trends_imd_notes.md`.\n",
        f"Data: IMD gridded rainfall (0.25 degrees) and temperature (1 degree), {first}-{last}, zero-filled-rain QC rule "
        "applied. Hamed-Rao modified Mann-Kendall (autocorrelation-corrected), Theil-Sen slope, Benjamini-Hochberg false "
        f"discovery rate at {T.ALPHA_FDR} for the maps (Wilks 2016). A cell-year needs 350 valid days; percentile "
        "thresholds are from 1961-1990 wet days.\n",
        "## Maps\n",
        "![rainfall trend maps](trends_imd_rain_maps.png)\n",
        "Blue is wetter (more, or heavier), red drier. Dots mark cells that remain significant after the FDR correction.\n",
    ]
    rows = []
    for name in T.RAIN_INDICES:
        s = res["map_summary"][name]
        rows.append([
            LABEL[name], f"{s['cells_tested']}", f"{s['naive_sig_share']:.1%}", f"{s['fdr_sig_share']:.1%}",
            f"{s['fdr_sig_increasing']}", f"{s['fdr_sig_decreasing']}", f"{s['share_positive_z']:.0%}",
        ])  # fmt: skip
    md.append(
        _table(
            [
                "Index",
                "Cells",
                "p < 0.05 (uncorrected)",
                "Significant after FDR",
                "Increasing",
                "Decreasing",
                "Share with positive trend statistic",
            ],
            rows,
        )
        + "\n"
    )
    md.append("## Regions\n")
    md.append("![regional series](trends_imd_regions.png)\n")
    reg = res["regions"]
    rows = []
    for _, r in reg[reg["index"].isin(["jjas_total", "rx1day", "r99_days", "days_ge150_total"])].iterrows():
        pe = f"{int(r.pettitt_year)}" if pd.notna(r.pettitt_year) else "-"
        rows.append([r.region, LABEL[r["index"]], f"{r['mean']:.2f}", f"{r.slope_decade:+.3f}", _p(r.p), pe])
    md.append(
        _table(
            ["Region", "Index", "Mean", "Sen slope / decade", "p (Hamed-Rao)", "Pettitt break year (p < 0.05)"], rows
        )
        + "\n"
    )
    md.append("## Heavy-rain days in central India against Roxy et al. (2017)\n")
    md.append(
        "Days at or above 150 mm summed over the cells of the box 18-28 N, 74.5-86.5 E (an approximation of their central "
        "India domain; the exact definition was not checked).\n"
    )
    rx = res["roxy"]
    md.append(_table(["Period", "Per year, first half", "Per year, second half", "Sen slope / decade", "p"],
        [[r.period, f"{r.events_per_year_first_half:.0f}", f"{r.events_per_year_second_half:.0f}", f"{r.slope_per_decade:+.1f}", _p(r.p)]
         for r in rx.itertuples()]) + "\n")  # fmt: skip
    md.append("## Return levels of one-day rainfall\n")
    md.append(
        "50-year return level of the wettest day of the year, 1991-2025 over 1951-1990, from a GEV fitted to the pooled "
        "yearly maxima of up to 100 cells per region (each cell divided by its own mean). 95% interval from 150 "
        "resamples of years. A ratio above 1 means the 50-year rainfall has become heavier.\n"
    )
    rl = res["return_levels"]
    md.append(_table(["Region", "Cells used", "Ratio", "95% interval"],
        [[r.region, str(r.cells_used), f"{r.ratio:.2f}", f"{r.lo:.2f} to {r.hi:.2f}"] for r in rl.itertuples()]) + "\n")  # fmt: skip
    md.append("## Temperature (context)\n")
    md.append("![temperature trends](trends_imd_temperature.png)\n")
    md.append(
        "Annual mean Tmax and Tmin on the native 1-degree nodes below 1000 m only (IMD temperature is unreliable in the "
        "mountains and the 0.25-degree cells repeat their 1-degree neighbour, so only nodes are tested). "
        "Dots on the map: significant after FDR.\n"
    )
    rows = []
    for var in ("tmax", "tmin"):
        d, s = res["temp"][var], res["temp"][var]["summary"]
        pet = f"{d['pettitt'][0]} ({d['pettitt'][2]:+.2f} deg C)" if d["pettitt"] else "-"
        rows.append([
            var, f"{d['india']['slope_decade']:+.3f}", _p(d["india"]["p"]), f"{d['after_1980']['slope_decade']:+.3f}",
            pet, f"{s['cells_tested']}", f"{s['fdr_sig_share']:.0%}",
        ])  # fmt: skip
    md.append(
        _table(
            [
                "Variable",
                "India mean, Sen / decade (all years)",
                "p",
                "Sen / decade since 1980",
                "Pettitt break",
                "Nodes",
                "Significant after FDR",
            ],
            rows,
        )
        + "\n"
    )
    return "\n".join(md)


def write_report(res: dict) -> Path:
    out = project_root() / "reports"
    write_figures(res, out)
    res["regions"].to_csv(out / "trends_imd_regions.csv", index=False, float_format="%.5g")
    res["return_levels"].to_csv(out / "trends_imd_return_levels.csv", index=False, float_format="%.5g")
    path = out / "trends_imd.md"
    path.write_text(build_report(res), encoding="utf-8")
    return path
