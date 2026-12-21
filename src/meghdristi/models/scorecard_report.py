"""Write reports/baselines.md, reports/baselines_scorecard.csv and the skill figure from a Scorecard."""

# ruff: noqa: E501  (prose lines of the generated markdown)

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import project_root
from meghdristi.models.scorecard import NWP_MODELS, STAT_MODELS, WINDOW, Scorecard

SHOW_LEADS = (1, 3, 5, 7)
LABEL = {
    "rain": "Rainfall (mm/day)",
    "tmax": "Maximum temperature (°C)",
    "tmin": "Minimum temperature (°C)",
}
MODEL_LABEL = {
    "climatology": "Climatology",
    "persistence": "Persistence",
    "damped_persistence": "Damped persistence",
    "ridge": "Ridge (harmonics + lags)",
    "raw_ecmwf": "Raw ECMWF IFS",
    "bias_corrected_ecmwf": "Bias-corrected ECMWF",
    "ridge_mos": "Ridge MOS on ECMWF",
    "ridge_mos_blocked": "Ridge MOS, unseen locations",
    "lgbm_mos": "LightGBM MOS",
    "lgbm_mos_blocked": "LightGBM MOS, unseen locations",
}
COLOURS = {
    "climatology": "#7f7f7f",
    "persistence": "#c9a227",
    "damped_persistence": "#e08a1e",
    "ridge": "#2a9d8f",
    "raw_ecmwf": "#c1121f",
    "bias_corrected_ecmwf": "#6a4c93",
    "ridge_mos": "#1d4ed8",
    "ridge_mos_blocked": "#7aa2f7",
    "lgbm_mos": "#0b6e4f",
    "lgbm_mos_blocked": "#74c69d",
}


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def _ci(v: float, lo: float, hi: float, digits: int = 2) -> str:
    if not np.isfinite(v):
        return "–"
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return f"{v:.{digits}f}"
    return f"{v:.{digits}f} ({lo:.{digits}f}–{hi:.{digits}f})"


def _pick(df: pd.DataFrame, **kw) -> pd.DataFrame:
    out = df
    for k, v in kw.items():
        out = out[out[k] == v] if np.isscalar(v) else out[out[k].isin(v)]
    return out


def _metric_table(
    rows: pd.DataFrame, var: str, domain_key: str, models: tuple[str, ...], metric: str, stratum: str = "all"
) -> str:
    sub = _pick(rows, variable=var, stratum=stratum)
    sub = sub[sub["stratum_type"].isin(["overall", "elevation"])]
    sub = sub[sub["domain"].str.contains(domain_key)]
    header = ["Model", *[f"Day {lead}" for lead in SHOW_LEADS]]
    body = []
    for m in models:
        cells = []
        for lead in SHOW_LEADS:
            r = sub[(sub["model"] == m) & (sub["lead"] == lead)]
            if r.empty:
                cells.append("–")
            elif metric == "rmse":
                x = r.iloc[0]
                cells.append(_ci(x["rmse"], x["rmse_lo"], x["rmse_hi"]))
            else:
                x = r.iloc[0]
                cells.append("0" if m == "climatology" else _ci(x["msess_clim"], x["msess_lo"], x["msess_hi"], 3))
        body.append([MODEL_LABEL[m], *cells])
    return _table(header, body)


def _strata_table(rows: pd.DataFrame, var: str, domain_key: str, models: tuple[str, ...], lead: int, kind: str) -> str:
    sub = _pick(rows, variable=var, lead=lead, stratum_type=kind)
    sub = sub[sub["domain"].str.contains(domain_key)]
    strata = list(dict.fromkeys(sub["stratum"]))
    body = []
    for m in models:
        cells = []
        for s in strata:
            r = sub[(sub["model"] == m) & (sub["stratum"] == s)]
            cells.append("–" if r.empty else ("0" if m == "climatology" else f"{r.iloc[0]['msess_clim']:.2f}"))
        body.append([MODEL_LABEL[m], *cells])
    return _table(["Model", *strata], body)


def write_figure(rows: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    variables = [v for v in LABEL if v in set(rows["variable"])]
    fig, axes = plt.subplots(2, len(variables), figsize=(4.3 * len(variables), 7.2), sharex=True, squeeze=False)
    for col, var in enumerate(variables):
        for row, (key, models) in enumerate((("all land", STAT_MODELS), ("NWP", (*STAT_MODELS, *NWP_MODELS)))):
            ax = axes[row, col]
            stratum = "all" if var == "rain" else "below 1000 m"
            sub = _pick(rows, variable=var, stratum=stratum)
            sub = sub[sub["stratum_type"].isin(["overall", "elevation"]) & sub["domain"].str.contains(key)]
            for m in models:
                r = sub[sub["model"] == m].sort_values("lead")
                if r.empty or m == "climatology":
                    continue
                ax.plot(r["lead"], r["msess_clim"], marker="o", ms=3.5, lw=1.8, color=COLOURS[m], label=MODEL_LABEL[m])
                if r["msess_lo"].notna().all():
                    ax.fill_between(r["lead"], r["msess_lo"], r["msess_hi"], color=COLOURS[m], alpha=0.12, lw=0)
            ax.axhline(0, color="#444", lw=1)
            ax.set_ylim(-0.8, 0.7)
            ax.grid(alpha=0.25)
            ax.set_title(
                f"{LABEL[var]}{'' if var == 'rain' else ', cells below 1000 m'}\n{'all land cells, 2022-2025' if row == 0 else '~100 NWP locations, Aug 2024-Jul 2025'}",
                fontsize=9,
            )
            if col == 0:
                ax.set_ylabel("MSE skill score vs climatology")
            if row == 1:
                ax.set_xlabel("Lead time (days)")
    handles: dict = {}
    for ax in axes.ravel():
        for h, lab in zip(*ax.get_legend_handles_labels(), strict=True):
            handles[lab] = h
    fig.legend(handles.values(), handles.keys(), loc="lower center", ncol=4, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def build_report(sc: Scorecard) -> str:
    rows = sc.rows
    variables = [v for v in LABEL if v in set(rows["variable"])]
    meta = sc.meta
    out = ["# Baseline models: first scorecard\n"]
    out.append(
        "Climatology, persistence, damped persistence, a ridge with harmonics and lags, raw ECMWF IFS forecasts, a "
        "bias-corrected ECMWF, and a ridge MOS on ECMWF, for 1-7 day forecasts of daily rain, Tmax and Tmin. "
        "Generated by `meghdristi models baselines`; every number below comes from `reports/baselines_scorecard.csv`.\n"
    )
    out.append("## How to read this\n")
    out.append(
        "- **Truth** is the IMD gridded product (rain 0.25°, temperature 1°), with the QC decisions applied (zero-filled rain cell-years masked, 10 cells dropped from rain).\n"
        "- **Splits:** models are fitted on 1981-2018, tuned on 2019-2021, and scored on **2022-2025** (part A, every land cell, "
        f"{meta['test_days']} days). Part B scores every model, including ECMWF, at {meta['nwp_locations']} locations over **{WINDOW[0][:7]} to {WINDOW[1][:7]}**, the months "
        "where ridge MOS can be tested after earlier months train it (rolling origin, 7-day embargo). The ECMWF archive starts in February 2024.\n"
        "- **Same pairs:** inside a table every model is scored on exactly the same (day, point) pairs.\n"
        "- **Forecast lead:** valid day V at lead L is issued on V - L; models may read observations up to V - L - 1 (the newest complete day at issue time).\n"
        "- **Intervals:** 95% block-bootstrap (14-day blocks) in brackets. **MSE skill score** = 1 - MSE / MSE of climatology: 1 is perfect, 0 equals climatology, negative is worse.\n"
        "- **ACC** is the pooled anomaly correlation against climatology. Verification at the other three targets (RH, wind, MSLP) waits for the ERA5 downloads.\n"
    )
    out.append("![MSE skill score vs lead](baselines_skill.png)\n")
    for var in variables:
        out.append(f"## {LABEL[var]}\n")
        if var == "rain":
            strata = [("all", "every cell")]
        else:
            out.append(
                "IMD's 1° temperature grid is smooth over mountains and disagrees with ERA5 and with the forecast model by "
                "many degrees above ~1000 m (see `reports/eda_imd_notes.md`), so the headline tables use cells below 1000 m. "
                "The second tables keep every cell and show how much the mountains distort the picture.\n"
            )
            strata = [("below 1000 m", "cells below 1000 m (headline)"), ("all", "every cell, including mountains")]
        out.append("### Part A: every land cell, 2022-2025\n")
        for key, label in strata:
            out.append(f"**{label}.** RMSE:\n")
            out.append(_metric_table(rows, var, "all land", STAT_MODELS, "rmse", key) + "\n")
            out.append("MSE skill score vs climatology:\n")
            out.append(_metric_table(rows, var, "all land", STAT_MODELS, "msess", key) + "\n")
        out.append("Skill score at day 3 by elevation band, season and region (no intervals):\n")
        for kind in ("elevation", "season", "region"):
            out.append(_strata_table(rows, var, "all land", STAT_MODELS, 3, kind) + "\n")
        out.append(f"### Part B: NWP locations, {WINDOW[0][:7]} to {WINDOW[1][:7]}\n")
        models_b = (*STAT_MODELS, *NWP_MODELS)
        for key, label in strata:
            out.append(f"**{label}.** RMSE:\n")
            out.append(_metric_table(rows, var, "NWP", models_b, "rmse", key) + "\n")
            out.append("MSE skill score vs climatology:\n")
            out.append(_metric_table(rows, var, "NWP", models_b, "msess", key) + "\n")
        out.append("Skill score at day 3 by elevation band (no intervals):\n")
        out.append(_strata_table(rows, var, "NWP", models_b, 3, "elevation") + "\n")
        dm = sc.dm[(sc.dm["variable"] == var)]
        if not dm.empty:
            pts = dm["points"].iloc[0]
            out.append(
                f"Diebold-Mariano tests on the daily mean squared error over {'every NWP location' if pts == 'all' else 'NWP locations below 1000 m'} "
                "(Newey-West, lead-aware). Each cell names the model with the lower error and the two-sided p-value; p below 0.05 is significant:\n"
            )
            body = []
            for (a, b), g in dm.groupby(["model_a", "model_b"], sort=False):
                cells = []
                for lead in SHOW_LEADS:
                    r = g[g["lead"] == lead]
                    if r.empty:
                        cells.append("–")
                    else:
                        x = r.iloc[0]
                        p = "<0.001" if x["p_value"] < 0.001 else f"{x['p_value']:.3f}"
                        cells.append(f"{MODEL_LABEL[x['better']]} (p {p})")
                b_label = "best statistical baseline" if b == "best_statistical" else MODEL_LABEL[b]
                body.append([f"{MODEL_LABEL[a]} vs {b_label}", *cells])
            out.append(_table(["Pair", *[f"Day {lead}" for lead in SHOW_LEADS]], body) + "\n")
    imp = meta.get("lgbm_importance", {})
    if imp:
        out.append("## What the LightGBM models use\n")
        out.append(
            "Share of total split gain, averaged over the leads and CV fits (a rough guide to which inputs carry the signal, not a causal statement):\n"
        )
        rows_imp = []
        for var in variables:
            parts = [v for k, v in imp.items() if k.startswith(f"{var}/")]
            if not parts:
                continue
            mean = pd.DataFrame(parts).mean().sort_values(ascending=False)
            rows_imp.append([LABEL[var], ", ".join(f"{k} {v:.0%}" for k, v in mean.head(6).items())])
        out.append(_table(["Target", "Top inputs"], rows_imp) + "\n")
    abl_path = project_root() / "reports" / "baselines_ablation.csv"
    if abl_path.exists():
        abl = pd.read_csv(abl_path)
        out.append("### Dropping one input group at a time\n")
        out.append(
            "LightGBM post-processing, time CV, same pairs (temperature below 1000 m), MSE skill score vs climatology. "
            "Generated by `meghdristi models ablation`:\n"
        )
        leads = sorted(abl["lead"].unique())
        body = []
        for var in variables:
            sub = abl[abl["variable"] == var]
            for variant in dict.fromkeys(sub["variant"]):
                vals = [sub[(sub["variant"] == variant) & (sub["lead"] == lead)]["msess_clim"] for lead in leads]
                body.append([LABEL[var], variant, *["–" if v.empty else f"{v.iloc[0]:.3f}" for v in vals]])
        out.append(_table(["Target", "Variant", *[f"Day {lead}" for lead in leads]], body) + "\n")
    out.append("## Setup details\n")
    out.append(
        f"- Annual harmonics chosen on the validation years: {', '.join(f'{v} {k}' for v, k in meta['harmonics'].items())}.\n"
        f"- Ridge penalty chosen on the validation years per variable and lead: "
        + "; ".join(f"{k}: {v:g}" for k, v in meta["ridge_lambda"].items())
        + ".\n"
    )
    return "\n".join(out)


def write_report(sc: Scorecard) -> Path:
    root = project_root() / "reports"
    root.mkdir(parents=True, exist_ok=True)
    sc.rows.to_csv(root / "baselines_scorecard.csv", index=False, float_format="%.5g")
    sc.dm.to_csv(root / "baselines_dm_tests.csv", index=False, float_format="%.5g")
    write_figure(sc.rows, root / "baselines_skill.png")
    text = build_report(sc)
    notes = root / "baselines_notes.md"
    if notes.exists():
        text += "\n" + notes.read_text(encoding="utf-8")
    path = root / "baselines.md"
    path.write_text(text, encoding="utf-8")
    return path
