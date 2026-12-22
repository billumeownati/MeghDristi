"""The daily forecast job: fetch today's ECMWF, post-process it, write a new live issue to the database.

    meghdristi pipeline forecast                 dry run: fetch, predict, save under data/interim/forecast/
    meghdristi pipeline forecast --publish       the same, then write the issue to the database and make it live

The raw fetch is saved (`raw_<date>.npz`) so a failed publish can be retried with `--reuse` without spending the
Open-Meteo quota again.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi import risk
from meghdristi.config import data_dir
from meghdristi.data import openmeteo_live as live
from meghdristi.db import mock
from meghdristi.models.operational import PRODUCT, TARGETS, OperationalModels

log = logging.getLogger(__name__)

LEADS = tuple(range(1, 8))  # days with the MeghDristi correction (tomorrow .. day 7)
TODAY = 0  # the issue day: raw ECMWF only, the correction model is trained for days 1-7
IST = "Asia/Kolkata"
MIN_VALID_SHARE = 0.9  # refuse to publish a layer with more than 10% missing cells
MIN_VALID_SHARE_ML_TEMPERATURE = 0.8  # the MeghDristi temperature layers leave out cells above 1,000 m (~15%)


def out_dir() -> Path:
    d = data_dir("interim") / "forecast"
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_grids(
    dates: pd.DatetimeIndex, raw: dict[str, np.ndarray], models: OperationalModels
) -> dict[tuple[str, int, str], np.ndarray]:
    """{(variable, lead, product): (cells,) in website units}. Day 0 of `dates` is the issue day."""
    grids: dict[tuple[str, int, str], np.ndarray] = {}
    coastal = risk.coastal_mask(models.lat, models.lon)
    for lead in (TODAY, *LEADS):
        valid = dates[lead]
        today = {v: raw[v][:, lead] for v in live.VARIABLES}
        for var in live.VARIABLES:
            display = live.to_display(var, today[var])
            grids[(var, lead, "ecmwf_raw")] = np.maximum(display, 0.0) if var == "rain" else display  # tiny negatives
        if lead == TODAY:
            continue
        for var in TARGETS:
            q = models.predict(var, lead, valid, today)
            for i, tau in enumerate(sorted(PRODUCT)):
                grids[(var, lead, PRODUCT[tau])] = q[i]
        if lead in models.amount:  # the rain map shows the expected amount; the median runs well below it
            grids[("rain", lead, "ml_mean")] = models.predict_rain_amount(lead, valid, today)
        for hazard, (var, product) in risk.HAZARDS.items():
            q = np.stack([grids[(var, lead, PRODUCT[tau])] for tau in sorted(PRODUCT)])
            grids[(var, lead, product)] = risk.levels(hazard, q, models.climatology(var, valid), coastal)
    return grids


def check_grids(grids: dict[tuple[str, int, str], np.ndarray], n_cells: int) -> None:
    """Refuse to publish something obviously broken."""
    for (var, lead, product), arr in grids.items():
        if arr.shape != (n_cells,):
            raise RuntimeError(f"{var}/{lead}/{product}: wrong shape {arr.shape}")
        share = float(np.isfinite(arr).mean())
        floor = (
            MIN_VALID_SHARE_ML_TEMPERATURE
            if product.startswith(("ml_", "risk_")) and var in ("tmax", "tmin")
            else MIN_VALID_SHARE
        )
        if share < floor:
            raise RuntimeError(f"{var}/{lead}/{product}: only {share:.0%} of cells have a value")
    for lead in LEADS:
        for var in TARGETS:
            p10, p50, p90 = (grids[(var, lead, f"ml_p{p}")] for p in (10, 50, 90))
            ok = np.isfinite(p10) & np.isfinite(p90)
            if (p10[ok] > p50[ok] + 1e-4).any() or (p50[ok] > p90[ok] + 1e-4).any():
                raise RuntimeError(f"{var}/{lead}: quantiles cross")


def summarise(grids: dict[tuple[str, int, str], np.ndarray]) -> pd.DataFrame:
    rows = []
    for (var, lead, product), a in grids.items():
        rows.append(
            {"variable": var, "lead": lead, "product": product, "valid": float(np.isfinite(a).mean()),
             "min": np.nanmin(a), "mean": np.nanmean(a), "max": np.nanmax(a)}
        )  # fmt: skip
    return pd.DataFrame(rows)


def pack(grids: dict[tuple[str, int, str], np.ndarray]) -> list[tuple[str, int, str, float, np.ndarray]]:
    return [(v, ld, p, mock.SCALES[v], mock.pack_int16(a, mock.SCALES[v])) for (v, ld, p), a in sorted(grids.items())]


def publish(conn, issue_date: pd.Timestamp, model_version: str, grids) -> int:
    """Write one issue and make it the live one, in a single transaction. Returns the issue id."""
    issued_at = issue_date.tz_localize(IST).to_pydatetime()
    packed = pack(grids)
    n_cells = len(packed[0][4])
    with conn.transaction():
        conn.execute("delete from forecast_issues where issued_at = %s and not is_mock", (issued_at,))
        issue_id = conn.execute(
            "insert into forecast_issues (issued_at, model_version, status, is_mock) values (%s, %s, 'loading', false) "
            "returning issue_id",
            (issued_at, model_version),
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                'insert into forecast_grids (issue_id, variable, lead, product, n_cells, scale, "offset", data) '
                "values (%s, %s, %s, %s, %s, %s, 0, %s)",
                [(issue_id, v, ld, p, n_cells, s, arr.tobytes()) for v, ld, p, s, arr in packed],
            )
        conn.execute("update forecast_issues set status = 'live', loaded_at = now() where issue_id = %s", (issue_id,))
        conn.execute(
            "update forecast_issues set status = 'retired' where status = 'live' and not is_mock and issue_id <> %s",
            (issue_id,),
        )
        conn.execute("select prune_old_issues()")
    return issue_id


def run_forecast(do_publish: bool = False, reuse: Path | None = None) -> dict:
    models = OperationalModels()
    n_cells = len(models.lat)
    if reuse is not None:
        z = np.load(reuse, allow_pickle=False)
        dates = pd.DatetimeIndex(pd.to_datetime(z["dates"]))
        raw = {v: z[v] for v in live.VARIABLES}
    else:
        dates, raw = live.fetch_forecast(models.lat, models.lon)
        np.savez_compressed(
            out_dir() / f"raw_{dates[0].date()}.npz", dates=dates.strftime("%Y-%m-%d").to_numpy(dtype="U10"), **raw
        )
    issue_date = dates[0]
    grids = build_grids(dates, raw, models)
    check_grids(grids, n_cells)
    np.savez_compressed(
        out_dir() / f"forecast_{issue_date.date()}.npz", **{f"{v}|{ld}|{p}": a for (v, ld, p), a in grids.items()}
    )
    version = f"{models.meta['version']}+nwp{models.meta['nwp_months'][1]}"
    result = {"issue_date": str(issue_date.date()), "model_version": version, "layers": len(grids), "published": False}
    if do_publish:
        from meghdristi.db.migrate import connect

        with connect() as conn:
            result["issue_id"] = publish(conn, issue_date, version, grids)
        result["published"] = True
    return result
