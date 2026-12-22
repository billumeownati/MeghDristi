"""Run the monsoon-region and ENSO/IOD analysis and write reports/monsoon.md with its figures."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import data_dir, project_root
from meghdristi.data.cube import open_cube
from meghdristi.models.truth import load_truth
from meghdristi.stats import eda
from meghdristi.stats import monsoon as M
from meghdristi.stats.eda_report import _map, _save, _table, state_names

log = logging.getLogger(__name__)

COLOURS = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#b07aa1", "#76b7b2", "#edc948", "#9c755f", "#ff9da7", "#bab0ac"]


def run_monsoon() -> dict:
    truth = load_truth(f"{M.YEARS[0]}-01-01", f"{M.YEARS[1]}-12-31", variables=("rain",))
    rain, dates = truth.data["rain"], truth.dates
    years, all_totals = M.jjas_totals(rain, dates)
    keep = M.usable_cells(all_totals)
    totals = all_totals[:, keep]
    cycle = M.monthly_cycle(rain, dates)[:, keep]
    cells = _subset(eda.Cells(open_cube("imd")), keep)
    lat_k = cells.lat
    log.info("cells with a usable record: %d of %d", keep.sum(), len(keep))

    indices = pd.read_csv(data_dir("interim") / "climate_indices.csv", parse_dates=["month"]).set_index("month")
    nino = M.jjas_index(indices["nino34"], years)
    dmi = M.jjas_index(indices["dmi"], years)
    if not (np.isfinite(nino).all() and np.isfinite(dmi).all()):
        raise ValueError("a climate index is missing a monsoon season; run `meghdristi data indices --force`")
    nino, dmi = M.detrend(nino), M.detrend(dmi)

    regions = M.choose_regions(cycle, totals, lat_k)
    labels = regions["labels"]
    names = state_names(cells)
    states = names.attrs["states"]

    series = {"All India": M.area_mean(totals, lat_k, np.ones(len(lat_k), dtype=bool))}
    info = []
    for c in range(regions["k"]):
        mask = labels == c
        label = f"R{c + 1}"
        series[label] = M.area_mean(totals, lat_k, mask)
        top = names[mask].value_counts().head(3).index.tolist()
        info.append(
            {
                "region": label,
                "cells": int(mask.sum()),
                "mainly": ", ".join(top),
                "jjas_mm": float(series[label].mean()),
                "cv_pct": float(100 * series[label].std() / series[label].mean()),
                "jjas_share_pct": float(100 * (cycle[5:9, mask].sum(axis=0) / cycle[:, mask].sum(axis=0)).mean()),
            }
        )

    anomalies = {name: M.detrend(s) for name, s in series.items()}
    summary = {name: M.series_summary(y, nino, dmi) for name, y in anomalies.items()}
    india = anomalies["All India"]
    out = {
        "years": years,
        "cells": cells,
        "state_geoms": states,
        "n_cells": int(keep.sum()),
        "n_all_cells": len(keep),
        "regions": regions,
        "region_info": pd.DataFrame(info),
        "summary": summary,
        "eof": eda.eof(M.standardise(totals), lat_k, 3),
        "maps": M.correlation_maps(totals, nino, dmi),
        "index_corr": float(M.corr(nino, dmi)),
        "rolling": {
            "nino": M.rolling_corr(india, nino),
            "nino_ci": M.rolling_interval(india, nino),
        },
        "swing": {name: M.chance_of_swing(y, nino) for name, y in anomalies.items()},
        "change": {name: M.period_change(y, nino, years) for name, y in anomalies.items()},
    }
    return out


def _subset(cells: eda.Cells, keep: np.ndarray) -> eda.Cells:
    """The cells picked by `keep`, in place; `load_truth` and `Cells` share the cell_id order."""
    cells.iy, cells.ix = cells.iy[keep], cells.ix[keep]
    cells.lat, cells.lon, cells.n = cells.lat[keep], cells.lon[keep], int(keep.sum())
    return cells


def write_figures(res: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    cells, geoms = res["cells"], res["state_geoms"]
    k = res["regions"]["k"]

    fig, ax = plt.subplots(figsize=(7.5, 8), constrained_layout=True)
    grid = cells.to_grid(res["regions"]["labels"].astype("float32"))
    extent = [
        cells.lon_axis[0] - 0.125,
        cells.lon_axis[-1] + 0.125,
        cells.lat_axis[0] - 0.125,
        cells.lat_axis[-1] + 0.125,
    ]
    ax.imshow(
        grid,
        origin="lower",
        extent=extent,
        cmap=ListedColormap(COLOURS[:k]),
        vmin=-0.5,
        vmax=k - 0.5,
        interpolation="nearest",
    )
    geoms.boundary.plot(ax=ax, linewidth=0.3, color="#333")
    ax.set(title=f"{k} monsoon rainfall regions", xlim=(66.5, 98.5), ylim=(6.5, 37.5), xticks=[], yticks=[])
    ax.legend(handles=[Patch(color=COLOURS[c], label=f"R{c + 1}") for c in range(k)], loc="lower right", frameon=False)
    _save(fig, out / "monsoon_regions.png")

    fig, ax = plt.subplots(1, 2, figsize=(12, 6), constrained_layout=True)
    for a, key, title in (
        (ax[0], "nino", "Nino-3.4, IOD held fixed"),
        (ax[1], "dmi", "IOD (DMI), Nino-3.4 held fixed"),
    ):
        _map(a, cells, res["maps"][key], geoms, title, "BrBG", -0.6, 0.6, "partial correlation")
        sig = res["maps"][f"{key}_significant"]
        a.scatter(cells.lon[sig], cells.lat[sig], s=0.6, c="k", linewidths=0)
    fig.suptitle("June-September rainfall against the two oceans, 1951-2025 (dots: significant, FDR 10%)", fontsize=12)
    _save(fig, out / "monsoon_correlations.png")

    fig, ax = plt.subplots(1, 3, figsize=(15, 5.2), constrained_layout=True)
    for i in range(3):
        share = res["eof"]["explained"][i] * 100
        limit = float(np.nanmax(np.abs(res["eof"]["patterns"][i])))
        _map(
            ax[i],
            cells,
            res["eof"]["patterns"][i],
            geoms,
            f"EOF {i + 1} ({share:.0f}%)",
            "RdBu",
            -limit,
            limit,
            "loading",
        )
    _save(fig, out / "monsoon_eof.png")

    mid = res["years"][: len(res["rolling"]["nino"])] + M.WINDOW // 2
    fig, ax = plt.subplots(figsize=(9, 4), constrained_layout=True)
    ci = res["rolling"]["nino_ci"]
    ax.fill_between(mid, ci[:, 0], ci[:, 1], color="#4e79a7", alpha=0.18, label="95% interval")
    ax.plot(mid, res["rolling"]["nino"], color="#4e79a7", label="Nino-3.4")
    ax.axhline(0, color="#333", linewidth=0.8)
    ax.set(
        title=f"All-India JJAS rainfall against Nino-3.4: {M.WINDOW}-year running correlation",
        xlabel="centre of window",
        ylabel="r",
    )
    ax.legend(frameon=False, fontsize=8)
    _save(fig, out / "monsoon_rolling.png")


def build_report(res: dict) -> str:
    info, summary = res["region_info"], res["summary"]
    k = res["regions"]["k"]

    def ci(t: tuple) -> str:
        return f"[{t[0]:+.2f}, {t[1]:+.2f}]"

    region_rows = [
        [r.region, f"{r.cells}", r.mainly, f"{r.jjas_mm:.0f}", f"{r.jjas_share_pct:.0f}%", f"{r.cv_pct:.0f}%"]
        for r in info.itertuples()
    ]
    k_rows = [[str(r.k), f"{r.stability:.2f}", f"{r.silhouette:.2f}"] for r in res["regions"]["scores"].itertuples()]
    tele_rows = [
        [
            name,
            f"{s['r_nino']:+.2f}",
            f"{s['r_dmi']:+.2f}",
            f"{s['partial_nino']:+.2f} {ci(s['partial_nino_ci'])}",
            f"{s['partial_dmi']:+.2f} {ci(s['partial_dmi_ci'])}",
            f"{100 * s['r2_both']:.0f}% ({100 * s['r2_both_ci'][0]:.0f}-{100 * s['r2_both_ci'][1]:.0f})",
            f"{100 * s['r2_both_adj']:.0f}%",
        ]
        for name, s in summary.items()
    ]
    change_rows = [
        [
            name,
            f"{c['early']:+.2f}",
            f"{c['late']:+.2f}",
            f"{c['diff']:+.2f} {ci(c['diff_ci'])}",
            f"{res['swing'][name]['min']:+.2f} to {res['swing'][name]['max']:+.2f}",
            f"{res['swing'][name]['p_std']:.2f}",
        ]
        for name, c in res["change"].items()
    ]
    maps = res["maps"]
    eof = res["eof"]["explained"] * 100
    lines = [
        "# Monsoon regions, ENSO and the Indian Ocean Dipole (RQ2)",
        "",
        f"IMD 0.25 degree rainfall, June-September (JJAS), {res['years'][0]}-{res['years'][-1]}. {res['n_cells']} of "
        f"{res['n_all_cells']} cells have a usable season in at least {M.MIN_YEAR_SHARE:.0%} of years. All series are "
        "linearly detrended. Relationships are same-season: they describe the monsoon, they do not forecast it. "
        "Generated by `meghdristi eda monsoon`; reading of the results is in `monsoon_notes.md`.",
        "",
        "## Regions",
        "",
        f"k-means on seasonal shape, amount and variability, and loadings on {M.N_EOF} EOFs. Stability is the mean "
        f"adjusted Rand index against the same clustering with years resampled ({M.N_STABILITY} times); k = {k} is the "
        "most stable.",
        "",
        _table(["k", "stability", "silhouette"], k_rows),
        "",
        _table(["Region", "cells", "mainly", "JJAS mm", "share of annual", "year-to-year CV"], region_rows),
        "",
        "![regions](monsoon_regions.png)",
        "",
        "## Leading modes of variability",
        "",
        f"EOFs of standardised JJAS anomalies explain {eof[0]:.1f}%, {eof[1]:.1f}% and {eof[2]:.1f}% of the variance.",
        "",
        "![EOFs](monsoon_eof.png)",
        "",
        "## What the two oceans explain",
        "",
        f"Correlation between the two indices themselves: {res['index_corr']:+.2f}. Intervals are bootstrap 95% over "
        "years. Explained variance is from a linear fit with both indices, with its adjusted value.",
        "",
        _table(
            ["Series", "r Nino", "r DMI", "partial Nino", "partial DMI", "variance explained", "adjusted"], tele_rows
        ),
        "",
        f"Cells significant at FDR 10%: Nino-3.4 {100 * maps['nino_significant'].mean():.0f}%, "
        f"DMI {100 * maps['dmi_significant'].mean():.0f}%.",
        "",
        "![correlation maps](monsoon_correlations.png)",
        "",
        "## Has the ENSO link weakened?",
        "",
        f"Correlation with Nino-3.4 before and from {M.SPLIT_YEAR}. The last column is the probability that a "
        f"correlation that never changed would give {M.WINDOW}-year running values at least this variable.",
        "",
        _table(
            ["Series", f"to {M.SPLIT_YEAR - 1}", f"from {M.SPLIT_YEAR}", "change", "running range", "p (chance)"],
            change_rows,
        ),
        "",
        "![running correlation](monsoon_rolling.png)",
        "",
    ]
    return "\n".join(lines)


def write_report(res: dict) -> Path:
    out = project_root() / "reports"
    out.mkdir(exist_ok=True)
    write_figures(res, out)
    web = project_root() / "web" / "public" / "research"
    for name in ("monsoon_regions.png", "monsoon_correlations.png"):
        shutil.copyfile(out / name, web / name)
    mid = res["years"][: len(res["rolling"]["nino"])] + M.WINDOW // 2
    log.info(
        "running correlation, centre years %d-%d: %s", mid[0], mid[-1], np.round(res["rolling"]["nino"], 2).tolist()
    )
    path = out / "monsoon.md"
    path.write_text(build_report(res), encoding="utf-8")
    return path
