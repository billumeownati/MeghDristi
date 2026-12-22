"""Check forecasts against what IMD then observed.

Two checks, two questions.

`check_recent`: how has the operational model done on months it never saw? It was trained up to July 2025, so every
later month of archived ECMWF forecasts is a fair test, at the ~100 locations of that archive. Observations are the
yearly IMD grids where they exist and the near-real-time grids after that.

`score_issues`: how did the forecasts actually published on the website do? Every stored issue is compared with the
near-real-time grids at all cells, one row per valid day, variable and lead, ready for the `verification` table.

Near-real-time temperatures come on a finer grid than the product the models learned, so they are averaged over the
1 degree box of each place first. Near-real-time values differ from the final yearly ones (about 0.7 degC on average
for maximum temperature), so small differences between forecasts mean little.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi import risk
from meghdristi.data import imd_realtime as rt
from meghdristi.db import mock
from meghdristi.evaluation import site_accuracy
from meghdristi.models import rain_amount
from meghdristi.models.operational import PRODUCT, TARGETS, OperationalModels

log = logging.getLogger(__name__)

FIRST_UNSEEN_DAY = "2025-08-01"  # the operational models are trained on February 2024 to July 2025
YEARLY_END = pd.Timestamp("2025-12-31")
LEADS = tuple(range(1, 8))
NWP_VARIABLES = ("tmax", "tmin", "rain", "rh", "wind", "mslp")
MAX_ELEVATION_M = 1000.0
LARGE_GAP_C = 3.0
RAW = "ecmwf_raw"
MEAN = "ml_mean"  # expected rainfall: what the rain map shows where it exists (models/rain_amount.py)
PRODUCTS = tuple(PRODUCT[t] for t in sorted(PRODUCT))  # P10, P50, P90


# --- observations ----------------------------------------------------------------------------------------------------


def observed_realtime(var: str, days: pd.DatetimeIndex, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """(days, places) near-real-time observations; NaN for days not on disk."""
    if var == "rain":
        return rt.at_points(var, days, lat, lon)
    return rt.at_points(var, days, np.floor(lat) + 0.5, np.floor(lon) + 0.5, half_width=0.5)


def elevation(models: OperationalModels) -> np.ndarray:
    from meghdristi.models import mos_ml as ML

    return models.static[:, list(ML.STATIC).index("elev_mean")]


def shown(layers: dict, var: str, lead: int) -> np.ndarray | None:
    """The MeghDristi value the website displays: expected rainfall for rain, otherwise the median."""
    mean = layers.get((var, lead, MEAN))
    return mean if mean is not None else layers.get((var, lead, "ml_p50"))


# --- metrics ---------------------------------------------------------------------------------------------------------


def errors(pred: np.ndarray, obs: np.ndarray, mask: np.ndarray) -> dict:
    d = (pred - obs)[mask]
    return {
        "n": int(d.size),
        "bias": float(d.mean()) if d.size else np.nan,
        "mae": float(np.abs(d).mean()) if d.size else np.nan,
        "rmse": float(np.sqrt((d**2).mean())) if d.size else np.nan,
    }


def band_coverage(p10: np.ndarray, p90: np.ndarray, obs: np.ndarray, mask: np.ndarray) -> float:
    inside = ((obs >= p10) & (obs <= p90))[mask]
    return float(inside.mean()) if inside.size else np.nan


# --- recent unseen months --------------------------------------------------------------------------------------------


def subset(models: OperationalModels, cells: np.ndarray) -> OperationalModels:
    """The same models restricted to some cells, so predicting at 100 places does not predict 4,964."""
    part = object.__new__(OperationalModels)
    part.meta, part.models, part.amount = models.meta, models.models, models.amount
    part.beta = {v: b[cells] for v, b in models.beta.items()}  # (cells, harmonics)
    part.sigma = {v: s[cells] for v, s in models.sigma.items()}
    part.static, part.lat, part.lon = models.static[cells], models.lat[cells], models.lon[cells]
    return part


def recent_forecasts(start: str = FIRST_UNSEEN_DAY, end: str | None = None, leads: tuple[int, ...] = LEADS,
                     bundle: Path | None = None):  # fmt: skip
    """Predictions and observations at the archive's places for every day from `start` to `end`.

    `bundle` is the folder of the models to run; by default the ones the daily job uses.
    """
    from meghdristi.models.nwp import load_nwp
    from meghdristi.models.truth import load_truth

    truth = load_truth(start, str(YEARLY_END.date()), variables=TARGETS)
    nwp = load_nwp(truth.cells, NWP_VARIABLES)
    models = subset(OperationalModels(bundle), nwp.cell_ids)
    rows = np.flatnonzero((nwp.dates >= pd.Timestamp(start)) & (nwp.dates <= pd.Timestamp(end or nwp.dates[-1])))
    days = nwp.dates[rows]

    preds: dict[tuple[str, int, str], np.ndarray] = {}
    clim: dict[str, np.ndarray] = {v: np.stack([models.climatology(v, d) for d in days]) for v in TARGETS}
    for var in TARGETS:
        for lead in leads:
            q = np.full((3, len(days), len(models.lat)), np.nan)
            for i, (row, day) in enumerate(zip(rows, days, strict=True)):
                today = {v: nwp.values[(v, lead)][row] for v in NWP_VARIABLES}
                q[:, i] = models.predict(var, lead, day, today)
            for k, product in enumerate(PRODUCTS):
                preds[(var, lead, product)] = q[k]
            preds[(var, lead, RAW)] = nwp.values[(var, lead)][rows].astype(float)
            if var == "rain" and lead in models.amount:
                preds[(var, lead, MEAN)] = np.stack(
                    [
                        models.predict_rain_amount(lead, day, {v: nwp.values[(v, lead)][row] for v in NWP_VARIABLES})
                        for row, day in zip(rows, days, strict=True)
                    ]
                )
        log.info("%s predicted for %d days", var, len(days))

    late = days > YEARLY_END
    if late.any():
        rt.fetch_days(days[late])
    obs: dict[str, np.ndarray] = {}
    for var in TARGETS:
        out = np.full((len(days), len(models.lat)), np.nan)
        out[~late] = truth.data[var][truth.dates.get_indexer(days[~late])][:, nwp.cell_ids]
        if late.any():
            out[late] = observed_realtime(var, days[late], models.lat, models.lon)
        obs[var] = out
    return days, models, preds, obs, clim


def score_recent(days: pd.DatetimeIndex, models, preds: dict, obs: dict, clim: dict) -> dict[str, pd.DataFrame]:
    """Error, coverage, by-month, large-disagreement and risk-level tables from `recent_forecasts`."""
    low = (elevation(models) < MAX_ELEVATION_M)[None, :]
    periods = {"2025 (final IMD grids)": days <= YEARLY_END, "2026 (near-real-time)": days > YEARLY_END}
    periods = {k: v for k, v in periods.items() if v.any()}
    leads = sorted({k[1] for k in preds})
    scores, gaps, levels, months, rain = [], [], [], [], []
    month_of = days.strftime("%Y-%m")
    coast = risk.coastal_mask(models.lat, models.lon)
    for var in TARGETS:
        for lead in leads:
            ml = shown(preds, var, lead)
            raw = preds[(var, lead, RAW)]
            p10, p90 = preds[(var, lead, "ml_p10")], preds[(var, lead, "ml_p90")]
            common = np.isfinite(ml) & np.isfinite(raw) & np.isfinite(obs[var]) & np.isfinite(clim[var])
            if var != "rain":
                common &= np.broadcast_to(low, common.shape)
            for period, sel in periods.items():
                mask = common & np.asarray(sel)[:, None]
                for name, pred in (("MeghDristi", ml), ("raw ECMWF", raw), ("climatology", clim[var])):
                    row = {"period": period, "variable": var, "lead": lead, "forecast": name}
                    row |= errors(pred, obs[var], mask)
                    if name == "MeghDristi":
                        row["coverage"] = band_coverage(p10, p90, obs[var], mask)
                    scores.append(row)
                if var == "rain" and (var, lead, MEAN) in preds:
                    methods = {"expected": ml, "median": preds[(var, lead, "ml_p50")], "raw ECMWF": raw}
                    table = rain_amount.score(methods, np.where(mask, obs[var], np.nan))
                    rain.append(table.assign(period=period, lead=lead))
            if lead == leads[0]:
                for month in month_of.unique():
                    mask = common & np.asarray(month_of == month)[:, None]
                    if not mask.any():
                        continue
                    for name, pred in (("MeghDristi", ml), ("raw ECMWF", raw)):
                        row = {"month": month, "variable": var, "lead": lead, "forecast": name}
                        months.append(row | errors(pred, obs[var], mask))
            if var != "rain":
                for side, far in (("cooler", ml - raw < -LARGE_GAP_C), ("warmer", ml - raw > LARGE_GAP_C)):
                    mask = common & far
                    m, r = errors(ml, obs[var], mask), errors(raw, obs[var], mask)
                    closer = float((np.abs(ml - obs[var]) < np.abs(raw - obs[var]))[mask].mean()) if m["n"] else np.nan
                    gaps.append(
                        {"variable": var, "lead": lead, "MeghDristi is": side, "n": m["n"],
                         "share of all": m["n"] / max(int(common.sum()), 1), "closer": closer,
                         "mae MeghDristi": m["mae"], "mae raw": r["mae"],
                         "bias MeghDristi": m["bias"], "bias raw": r["bias"]}
                    )  # fmt: skip
        levels += _risk_rows(var, leads, preds, obs[var], clim[var], coast, low)
    tables = {"scores": scores, "gaps": gaps, "risk": levels, "months": months}
    out = {name: pd.DataFrame(rows) for name, rows in tables.items()}
    out["rain"] = pd.concat(rain, ignore_index=True) if rain else pd.DataFrame()
    return out


def _risk_rows(var, leads, preds, obs, clim, coast, low) -> list[dict]:
    hazard = next(h for h, (v, _) in risk.HAZARDS.items() if v == var)
    coastal = np.broadcast_to(coast[None, :], obs.shape)
    thr = risk.thresholds(hazard, clim, coastal)
    rows = []
    for lead in leads:
        q = np.stack([preds[(var, lead, p)] for p in PRODUCTS])
        level = risk.levels(hazard, q, clim, coastal)
        valid = np.isfinite(level) & np.isfinite(obs)
        if var != "rain":
            valid &= np.broadcast_to(low, obs.shape)
        with np.errstate(invalid="ignore"):
            event = obs <= thr if hazard == "cold" else obs >= thr
        flagged, happened = (level >= 1)[valid], event[valid]
        rows.append(
            {"hazard": hazard, "lead": lead, "events": int(happened.sum()), "flagged": int(flagged.sum()),
             "hits": int((flagged & happened).sum())}
        )  # fmt: skip
    return rows


# --- published issues ------------------------------------------------------------------------------------------------


def load_issues(conn) -> list[dict]:
    """Every stored real issue with its MeghDristi and raw ECMWF layers for the three scored variables."""
    heads = conn.execute(
        "select issue_id, (issued_at at time zone 'Asia/Kolkata')::date, model_version from forecast_issues "
        "where not is_mock and status in ('live', 'retired') order by issued_at"
    ).fetchall()
    issues = []
    for issue_id, issue_date, version in heads:
        layers = conn.execute(
            'select variable, lead, product, scale, "offset", data from forecast_grids '
            "where issue_id = %s and variable = any(%s) and product = any(%s) and lead >= 1",
            (issue_id, list(TARGETS), [*PRODUCTS, MEAN, RAW]),
        ).fetchall()
        grids = {
            (v, ld, p): mock.unpack_int16(np.frombuffer(bytes(data), dtype="<i2"), scale, offset)
            for v, ld, p, scale, offset, data in layers
        }
        issues.append({"date": pd.Timestamp(issue_date), "model_version": version, "grids": grids})
    return issues


def due(issues: list[dict], today: pd.Timestamp, done: set) -> list[tuple]:
    """(valid day, variable, lead, issue) whose day has passed and that is not scored yet."""
    out = []
    for issue in issues:
        for var, lead in sorted({(v, ld) for v, ld, _ in issue["grids"]}):
            valid = issue["date"] + pd.Timedelta(days=lead)
            if valid < today and (valid.date(), var, lead, issue["model_version"]) not in done:
                out.append((valid, var, lead, issue))
    return out


def score_day(var: str, grids: dict, lead: int, obs: np.ndarray, elev: np.ndarray) -> list[dict]:
    """Scores of one layer against one day's observations: one row for MeghDristi, one for raw ECMWF."""
    ml, raw = shown(grids, var, lead), grids.get((var, lead, RAW))
    if ml is None or raw is None:
        return []
    mask = np.isfinite(ml) & np.isfinite(raw) & np.isfinite(obs)
    if var != "rain":
        mask &= elev < MAX_ELEVATION_M
    if not mask.any():
        return []
    rows = []
    for product, pred in (("meghdristi", ml), (RAW, raw)):
        row = errors(pred, obs, mask) | {"product": product, "coverage": None}
        if product == "meghdristi":
            row["coverage"] = band_coverage(grids[(var, lead, "ml_p10")], grids[(var, lead, "ml_p90")], obs, mask)
        rows.append(row)
    return rows


def score_issues(issues: list[dict], models: OperationalModels, today: pd.Timestamp, done: set) -> list[dict]:
    todo = due(issues, today, done)
    if not todo:
        return []
    for var in TARGETS:
        rt.fetch_days(pd.DatetimeIndex(sorted({valid for valid, v, _, _ in todo if v == var})), (var,))
    elev = elevation(models)
    cache: dict[tuple, np.ndarray] = {}
    rows = []
    for valid, var, lead, issue in todo:
        if (var, valid) not in cache:
            cache[(var, valid)] = observed_realtime(var, pd.DatetimeIndex([valid]), models.lat, models.lon)[0]
        for row in score_day(var, issue["grids"], lead, cache[(var, valid)], elev):
            version = issue["model_version"] if row["product"] == "meghdristi" else RAW
            rows.append(
                {"valid_date": valid.date(), "variable": var, "lead": lead, "model_version": version,
                 "issue_version": issue["model_version"], "n": row["n"], "rmse": row["rmse"], "bias": row["bias"],
                 "coverage": row["coverage"]}
            )  # fmt: skip
    return rows


def scored(conn) -> set:
    """Keys already in the `verification` table, keyed by the MeghDristi model version."""
    rows = conn.execute("select valid_date, variable, lead, model_version from verification").fetchall()
    return {(d, v, ld, m) for d, v, ld, m in rows if m != RAW}


def save(conn, rows: list[dict]) -> int:
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            "insert into verification (valid_date, variable, lead, model_version, n, rmse, bias, coverage) "
            "values (%(valid_date)s, %(variable)s, %(lead)s, %(model_version)s, %(n)s, %(rmse)s, %(bias)s, "
            "%(coverage)s) on conflict (valid_date, variable, lead, region, model_version) do update set "
            "n = excluded.n, rmse = excluded.rmse, bias = excluded.bias, coverage = excluded.coverage",
            rows,
        )
    return len(rows)


def run_published(do_save: bool = False, today: pd.Timestamp | None = None) -> dict:
    """Score the published issues whose days have passed; with `do_save`, store the rows."""
    from meghdristi.db.migrate import connect

    today = today or pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).normalize()
    models = OperationalModels()
    with connect() as conn:
        done = scored(conn) if do_save else set()
        issues = load_issues(conn)
        conn.commit()
        rows = score_issues(issues, models, today, done)
        if do_save and rows:
            save(conn, rows)
    return {"issues": len(issues), "rows": rows, "saved": len(rows) if do_save else 0}


# --- report ----------------------------------------------------------------------------------------------------------


def build_report(days: pd.DatetimeIndex, tables: dict[str, pd.DataFrame], n_places: int) -> str:
    scores, gaps, levels = tables["scores"], tables["gaps"], tables["risk"]
    names = {"tmax": "Maximum temperature (degC)", "tmin": "Minimum temperature (degC)", "rain": "Rain (mm/day)"}
    lines = [
        "# Recent forecasts against observations",
        "",
        f"Generated by `meghdristi models verify-recent`. {days[0].date()} to {days[-1].date()}, {n_places} places,",
        "months the operational models never saw. Temperature is scored below 1,000 m. 2026 observations are IMD's",
        "near-real-time grids. Archived ECMWF forecasts, not the runs the website used. Reading: "
        "`verification_notes.md`.",
        "",
    ]
    for var, title in names.items():
        lines += [f"## {title}", ""]
        for period, g in scores[scores.variable == var].groupby("period"):
            lines += [f"### {period}", ""]
            lines += ["| Day | n | MAE MeghDristi | MAE raw ECMWF | MAE climatology | RMSE MeghDristi | RMSE raw "
                      "| bias MeghDristi | bias raw | 80% band holds |", "|---|" + "---|" * 9]  # fmt: skip
            for lead, h in g.groupby("lead"):
                by = h.set_index("forecast")
                ml, raw, clim = by.loc["MeghDristi"], by.loc["raw ECMWF"], by.loc["climatology"]
                lines.append(
                    f"| {lead} | {int(ml.n)} | {ml.mae:.2f} | {raw.mae:.2f} | {clim.mae:.2f} | {ml.rmse:.2f} "
                    f"| {raw.rmse:.2f} | {ml.bias:+.2f} | {raw.bias:+.2f} | {ml.coverage:.0%} |"
                )
            lines.append("")
    if len(tables["rain"]):
        lines += ["## Rain: expected amount against the median", ""]
        lines += ["CSI: of the 'at least this much' days forecast or observed, the share that were both;",
                  "frequency is forecast days over observed days (1 is right).", ""]  # fmt: skip
        lines += ["| Period | Day | Forecast | bias | MAE | RMSE | CSI 2.5 mm | CSI 15.6 mm | CSI 64.5 mm "
                  "| frequency 2.5 mm | frequency 64.5 mm |", "|---|" + "---|" * 10]  # fmt: skip
        for r in tables["rain"].to_dict("records"):
            lines.append(
                f"| {r['period'][:4]} | {r['lead']} | {r['method']} | {r['bias']:+.2f} | {r['mae']:.2f} "
                f"| {r['rmse']:.2f} | {r['csi_2.5']:.2f} | {r['csi_15.6']:.2f} | {r['csi_64.5']:.2f} "
                f"| {r['freq_2.5']:.2f} | {r['freq_64.5']:.2f} |"
            )
        lines.append("")
    lines += ["## Month by month, one day ahead", ""]
    lines += ["MAE, MeghDristi / raw ECMWF.", "", "| Month | Max temp | Min temp | Rain |", "|---|---|---|---|"]
    mae = tables["months"].pivot_table(index="month", columns=["variable", "forecast"], values="mae")
    for month, r in mae.iterrows():
        cells = [f"{r[(v, 'MeghDristi')]:.2f} / {r[(v, 'raw ECMWF')]:.2f}" for v in TARGETS]
        lines.append(f"| {month} | " + " | ".join(cells) + " |")
    lines.append("")
    lines += [f"## Where the two differ by more than {LARGE_GAP_C:.0f} degC", ""]
    lines += ["| Variable | Day | MeghDristi is | cases | share | MeghDristi closer | MAE MeghDristi | MAE raw |"]
    lines += ["|---|---|---|---|---|---|---|---|"]
    for _, r in gaps.iterrows():
        closer = "n/a" if not r.n else f"{r.closer:.0%}"
        lines.append(
            f"| {r.variable} | {r.lead} | {r['MeghDristi is']} | {r.n} | {r['share of all']:.1%} | {closer} "
            f"| {r['mae MeghDristi']:.2f} | {r['mae raw']:.2f} |"
        )
    lines += ["", "## Risk levels (possible or higher)", ""]
    lines += ["| Hazard | Day | Events | Flags | Caught | False alarms |", "|---|---|---|---|---|---|"]
    for r in levels.itertuples():
        caught = "n/a" if not r.events else f"{r.hits / r.events:.0%}"
        false = "n/a" if not r.flagged else f"{(r.flagged - r.hits) / r.flagged:.0%}"
        lines.append(f"| {r.hazard} | {r.lead} | {r.events} | {r.flagged} | {caught} | {false} |")
    return "\n".join(lines) + "\n"


def write_report(start: str = FIRST_UNSEEN_DAY, end: str | None = None, out: Path | None = None) -> Path:
    from meghdristi.config import project_root

    days, models, preds, obs, clim = recent_forecasts(start, end)
    have = np.zeros(len(days), dtype=bool)
    for var in TARGETS:
        have |= np.isfinite(obs[var]).any(axis=1)
    last = np.flatnonzero(have)[-1]
    tables = score_recent(days, models, preds, obs, clim)
    out = out or project_root() / "reports" / "verification.md"
    out.write_text(build_report(days[: last + 1], tables, len(models.lat)), encoding="utf-8")
    tables["scores"].to_csv(out.with_name("verification_scores.csv"), index=False, float_format="%.4f")
    if out == project_root() / "reports" / "verification.md":
        site_accuracy.write_past()  # the website's accuracy page shows the same numbers
    return out
