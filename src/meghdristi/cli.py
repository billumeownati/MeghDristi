"""Command-line entry point: `uv run meghdristi <command>`."""

from __future__ import annotations

import logging

import typer

app = typer.Typer(help="MeghDristi pipeline commands.", no_args_is_help=True)
data_app = typer.Typer(help="Download and prepare data.", no_args_is_help=True)
pipeline_app = typer.Typer(help="Daily forecast job.")
app.add_typer(data_app, name="data")
qc_app = typer.Typer(help="Data quality control.", no_args_is_help=True)
app.add_typer(qc_app, name="qc")
db_app = typer.Typer(help="Postgres (Neon): migrations and seed data.", no_args_is_help=True)
app.add_typer(db_app, name="db")
models_app = typer.Typer(help="Baseline and forecast models.", no_args_is_help=True)
app.add_typer(models_app, name="models")
eda_app = typer.Typer(help="Exploratory analysis.", no_args_is_help=True)
app.add_typer(eda_app, name="eda")
app.add_typer(pipeline_app, name="pipeline")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(message)s")


@data_app.command("indices")
def indices(force: bool = typer.Option(False, help="Re-download even if present.")) -> None:
    """Niño-3.4 and DMI monthly indices."""
    from meghdristi.data.climate_indices import fetch_indices

    df = fetch_indices(force=force)
    typer.echo(df.tail(3).to_string())


@data_app.command("imd")
def imd_cmd(
    var: str = typer.Argument(..., help="rain | tmax | tmin"),
    start: int = typer.Option(1951, help="First year."),
    end: int = typer.Option(2025, help="Last year."),
) -> None:
    """IMD gridded daily data, one year at a time (resumable)."""
    from meghdristi.data.imd import fetch_range

    paths = fetch_range(var, start, end)
    typer.echo(f"{len(paths)} yearly files in data/interim/imd/{var}/")


@data_app.command("downscale-fields")
def data_downscale_fields_cmd() -> None:
    """Fetch the coarse and fine reanalysis fields for the downscaling study from Earth Engine (2001-2019)."""
    from meghdristi.data.gee_downscale import fetch_all

    fetch_all()


@data_app.command("cells")
def cells_cmd(year: int = typer.Option(2023, help="IMD rainfall year used to derive the land mask.")) -> None:
    """Export the IMD land-cell list to web/data/cells.json (needs `data imd rain` for that year)."""
    from meghdristi.data.grid import export_cells_json

    typer.echo(str(export_cells_json(year)))


@data_app.command("locations")
def locations_cmd(n: int = typer.Option(500, help="Number of training locations.")) -> None:
    """Sample forecasting locations spread over the IMD land grid -> data/interim/locations.csv."""
    from meghdristi.data.locations import build_locations

    typer.echo(str(build_locations(n)))


@data_app.command("openmeteo")
def openmeteo_cmd(
    start: str = typer.Option("2024-02", help="First month, YYYY-MM (the archive begins 2024-02)."),
    end: str = typer.Option("", help="Last month, YYYY-MM (default: last full month)."),
    limit: int = typer.Option(150, help="Use the first N locations (farthest-point order). 0 = all."),
) -> None:
    """Archived ECMWF IFS forecasts at leads 1-7 for the sampled locations (resumable, incremental).

    The free API allows ~1,300 location-months per day, so raise --limit gradually over several days.
    """
    import pandas as pd

    from meghdristi.config import data_dir
    from meghdristi.data.openmeteo import DailyLimitReached, EmptyMonth, fetch_range, last_full_month

    locs = pd.read_csv(data_dir("interim") / "locations.csv")
    if limit:
        locs = locs.head(limit)
    try:
        paths = fetch_range(locs, start, end or last_full_month())
    except DailyLimitReached as exc:
        typer.echo(f"Open-Meteo daily limit reached ({exc}). Finished work is saved; rerun tomorrow.")
        raise typer.Exit(code=2) from exc
    except EmptyMonth as exc:
        typer.echo(f"Archive has no data: {exc}")
        raise typer.Exit(code=3) from exc
    typer.echo(f"{len(paths)} monthly files in data/raw/openmeteo/previous_runs/")


@data_app.command("era5")
def era5_cmd(
    group: str = typer.Argument(..., help="mean | max | min | sum | land_max | land_min"),
    start: int = typer.Option(1981, help="First year."),
    end: int = typer.Option(0, help="Last year (default: this year; incomplete months are skipped)."),
) -> None:
    """ERA5 / ERA5-Land daily statistics (IST days) from CDS, one request at a time (resumable)."""
    import pandas as pd

    from meghdristi.data.era5 import GROUPS, fetch_range

    if group not in GROUPS:
        raise typer.BadParameter(f"group must be one of {', '.join(GROUPS)}")
    paths = fetch_range(group, start, end or pd.Timestamp.now().year)
    typer.echo(f"{len(paths)} files in data/raw/era5/{group}/")


@data_app.command("boundaries")
def boundaries_cmd() -> None:
    """Survey of India state and district boundaries, from the National Water Data Portal."""
    import json

    from meghdristi.data.boundaries import fetch_boundaries, summarize

    typer.echo(json.dumps(summarize(fetch_boundaries()), indent=2))


@data_app.command("heat-fields")
def heat_fields_cmd() -> None:
    """Yearly humid-heat and rain figures from ERA5-Land, 1951-2025, via Earth Engine (resumable)."""
    from meghdristi.data.gee_heat import fetch_all

    fetch_all()


@data_app.command("static-features")
def static_features_cmd(
    groups: str = typer.Option("", help="Comma list of dem,slope,tpi,landcover,built,modis (default all)."),
) -> None:
    """Terrain, land cover, built-up, NDVI and LST per grid cell from Earth Engine (resumable)."""
    from meghdristi.data.gee import export_static_features

    typer.echo(str(export_static_features([g for g in groups.split(",") if g] or None)))


@data_app.command("cube")
def cube_cmd(name: str = typer.Argument("imd", help="imd | era5 | era5land | all")) -> None:
    """Build Zarr cubes on the IMD 0.25 degree grid under data/interim/cube/ (rebuilds from scratch)."""
    from meghdristi.data.cube import BUILDERS

    names = list(BUILDERS) if name == "all" else [name]
    for n in names:
        if n not in BUILDERS:
            raise typer.BadParameter(f"unknown cube {n!r}; choose from {', '.join(BUILDERS)} or all")
        try:
            typer.echo(f"{n}: {BUILDERS[n]()}")
        except FileNotFoundError as err:
            typer.echo(f"{n}: skipped ({err})")


@qc_app.command("imd")
def qc_imd_cmd() -> None:
    """Quality-control and homogeneity checks on the IMD rain/tmax/tmin files; writes reports/imd_qc.md."""
    from meghdristi.data.imd_qc import run_qc
    from meghdristi.data.imd_qc_report import write_report

    typer.echo(str(write_report(run_qc())))


def _db_connection():
    from meghdristi.db.migrate import MissingDatabaseUrl, connect

    try:
        return connect()
    except MissingDatabaseUrl as err:
        typer.echo(str(err), err=True)
        raise typer.Exit(code=2) from None


@db_app.command("migrate")
def db_migrate_cmd() -> None:
    """Apply pending SQL migrations (uses DATABASE_URL, a direct non-pooled Neon connection string)."""
    from meghdristi.db.migrate import migrate

    with _db_connection() as conn:
        ran = migrate(conn)
    typer.echo(f"applied: {', '.join(ran)}" if ran else "nothing to apply")


@db_app.command("grants")
def db_grants_cmd() -> None:
    """Give the read-only role web_reader SELECT on every table (no-op if the role does not exist)."""
    from meghdristi.db.migrate import apply_grants

    with _db_connection() as conn:
        apply_grants(conn)
    typer.echo("grants applied")


@db_app.command("status")
def db_status_cmd() -> None:
    """Applied and pending migrations and the row count of every table."""
    from meghdristi.db.migrate import status

    with _db_connection() as conn:
        info = status(conn)
    typer.echo(f"applied: {info['applied']}  pending: {info['pending']}")
    for table, n in info["rows"].items():  # type: ignore[union-attr]
        typer.echo(f"  {table:<20} {n:>8}")


@db_app.command("seed")
def db_seed_cmd(
    only: str = typer.Option("", help="geography, places or mock (default geography and mock)."),
    force: bool = typer.Option(False, help="Reload geography although real forecasts exist (their grids are kept)."),
) -> None:
    """Load states, districts, cells and places, then the placeholder forecast the website shows until models exist."""
    from meghdristi.db.seed import seed_geography, seed_mock, seed_places

    if only not in {"", "geography", "places", "mock"}:
        raise typer.BadParameter("only must be geography, places or mock")
    with _db_connection() as conn:
        if only in {"", "geography"}:
            typer.echo(f"geography: {seed_geography(conn, force=force)}")
        if only == "places":
            typer.echo(f"places: {seed_places(conn)}")
        if only in {"", "mock"}:
            typer.echo(f"mock forecast: {seed_mock(conn)}")
        conn.commit()


@models_app.command("baselines")
def models_baselines_cmd(
    leads: str = typer.Option("1,2,3,4,5,6,7", help="Comma-separated lead days."),
    no_nwp: bool = typer.Option(False, "--no-nwp", help="Skip the ECMWF comparison (part B)."),
    ml_leads: str = typer.Option("1,3,5,7", help="Leads for the LightGBM models (empty to skip them)."),
) -> None:
    """Score climatology, persistence, ridge and the ECMWF baselines; writes reports/baselines.md."""
    from meghdristi.models.scorecard import run_scorecard
    from meghdristi.models.scorecard_report import write_report

    lead_list = tuple(int(x) for x in leads.split(",") if x.strip())
    ml = tuple(int(x) for x in ml_leads.split(",") if x.strip())
    typer.echo(str(write_report(run_scorecard(leads=lead_list, with_nwp=not no_nwp, ml_leads=ml))))


@models_app.command("quantiles")
def models_quantiles_cmd() -> None:
    """Forecast bands (P10-P90) from LightGBM quantile models, conformally calibrated; scored with pinball/coverage."""
    from meghdristi.models.quantiles import run_quantiles
    from meghdristi.models.quantiles_report import write_quantile_report

    scores, tests = run_quantiles()
    typer.echo(str(write_quantile_report(scores, tests)))


@models_app.command("risk-backtest")
def models_risk_backtest_cmd() -> None:
    """Score the heat-wave, cold-wave and heavy-rain risk levels on held-out months (reports/risk.md)."""
    from meghdristi.models.risk_backtest import run_backtest, write_report

    typer.echo(f"wrote {write_report(run_backtest())}")


@models_app.command("train-operational")
def models_train_operational_cmd() -> None:
    """Fit the models used by the daily forecast job and write models/operational/."""
    from meghdristi.models.operational import train_operational

    typer.echo(str(train_operational()))


@models_app.command("retrain")
def models_retrain_cmd() -> None:
    """Fit the daily models on a longer history into models/candidate/ (the daily job is not touched)."""
    from meghdristi.models.retrain import train_candidate

    typer.echo(str(train_candidate()))


@models_app.command("compare-candidate")
def models_compare_candidate_cmd() -> None:
    """Score models/candidate against models/operational on later months; writes reports/retraining.md."""
    from meghdristi.models.retrain import compare

    typer.echo(str(compare()))


@models_app.command("rain-method")
def models_rain_method_cmd() -> None:
    """Compare median, mean and Tweedie rain forecasts on the training period (reports/rain_selection.csv)."""
    from meghdristi.config import project_root
    from meghdristi.models.rain_amount import select

    path = project_root() / "reports" / "rain_selection.csv"
    select().to_csv(path, index=False, float_format="%.4f")
    typer.echo(str(path))


@models_app.command("train-rain-amount")
def models_train_rain_amount_cmd() -> None:
    """Refit only the expected-rainfall models, on the same days as the shipped quantile models."""
    from meghdristi.models.rain_amount import train

    typer.echo(str(train()))


@models_app.command("downscale")
def models_downscale_cmd() -> None:
    """Downscale ERA5 over Northeast India and West Bengal and score it (reports/downscaling.md)."""
    from meghdristi.models.downscale_report import run

    typer.echo(str(run()))


@models_app.command("unet")
def models_unet_cmd() -> None:
    """Train the downscaling U-Net (needs PyTorch and ideally a GPU); `models downscale` then scores it."""
    from meghdristi.models.unet import run_all

    run_all()


@models_app.command("unet-unseen")
def models_unet_unseen_cmd() -> None:
    """Try U-Net variants at places left out, choosing on the tuning years (reports/unet_unseen.csv)."""
    from meghdristi.models.unet_unseen import run

    typer.echo(run())


@models_app.command("explain")
def models_explain_cmd() -> None:
    """Where the LightGBM post-processing helps (elevation, region, season) and what it uses (reports/explain.md)."""
    from meghdristi.models.explain import contributions, stratified_skill
    from meghdristi.models.explain_report import write_report

    strata, per_loc = stratified_skill()
    groups, corr = contributions()
    typer.echo(str(write_report(strata, per_loc, groups, corr)))


@models_app.command("ablation")
def models_ablation_cmd() -> None:
    """Drop one input group at a time from the LightGBM post-processing; writes reports/baselines_ablation.csv."""
    from meghdristi.config import project_root
    from meghdristi.models.ablation import run_ablation

    out = project_root() / "reports" / "baselines_ablation.csv"
    df = run_ablation()
    df.to_csv(out, index=False, float_format="%.5g")
    typer.echo(df.pivot_table(index=["variable", "variant"], columns="lead", values="msess_clim").round(3).to_string())


@eda_app.command("imd")
def eda_imd_cmd() -> None:
    """IMD cube: climatologies, distributions, autocorrelation, EOFs, case studies; writes reports/eda_imd.md."""
    from meghdristi.stats.eda_report import run_eda, write_report

    typer.echo(str(write_report(run_eda())))


@eda_app.command("trends")
def eda_trends_cmd() -> None:
    """RQ1: Mann-Kendall/Sen trends of rainfall extremes and temperature, FDR maps; writes reports/trends_imd.md."""
    from meghdristi.stats.trends_report import run_trends, write_report

    typer.echo(str(write_report(run_trends())))


@eda_app.command("climate")
def eda_climate_cmd() -> None:
    """Humid heat, the IMD heavy-rain step against ERA5-Land, and the climate explorer's data."""
    from meghdristi.stats.climate import run

    typer.echo(str(run()))


@eda_app.command("monsoon")
def eda_monsoon_cmd() -> None:
    """RQ2: monsoon rainfall regions, ENSO/IOD correlations and their stability; writes reports/monsoon.md."""
    from meghdristi.stats.monsoon_report import run_monsoon, write_report

    typer.echo(str(write_report(run_monsoon())))


@models_app.command("verify-recent")
def verify_recent_cmd(
    start: str = typer.Option("2025-08-01", help="First day to score."),
    end: str = typer.Option(None, help="Last day to score (default: the newest archived)."),
) -> None:
    """Score the operational models on months they never saw; writes reports/verification.md."""
    from meghdristi.evaluation.verify import write_report

    typer.echo(str(write_report(start, end)))


@pipeline_app.command("verify")
def pipeline_verify_cmd(save: bool = typer.Option(False, help="Store the scores in the verification table.")) -> None:
    """Compare the published forecasts whose days have passed with IMD's near-real-time observations."""
    from meghdristi.evaluation.verify import run_published

    result = run_published(do_save=save)
    typer.echo(f"{result['issues']} issues, {len(result['rows'])} day/variable scores, {result['saved']} saved")
    for r in result["rows"]:
        typer.echo(
            f"{r['valid_date']} {r['variable']:5s} day {r['lead']} {r['model_version']:24s} n={r['n']:5d} "
            f"rmse={r['rmse']:.2f} bias={r['bias']:+.2f}"
            + ("" if r["coverage"] is None else f" band={r['coverage']:.0%}")
        )


@data_app.command("gazetteer")
def gazetteer_cmd(force: bool = typer.Option(False, help="Re-download.")) -> None:
    """Indian towns and villages from GeoNames (for place search)."""
    from meghdristi.data.gazetteer import load_gazetteer

    df = load_gazetteer(force=force)
    typer.echo(f"{len(df)} places: {df['kind'].value_counts().to_dict()}")


@data_app.command("web-boundaries")
def web_boundaries_cmd() -> None:
    """Simplified India outline and state lines for the website (web/public/data/india-boundaries.json)."""
    from meghdristi.data.boundaries_web import write_boundaries

    typer.echo(str(write_boundaries()))


@data_app.command("catalog-check")
def catalog_check_cmd() -> None:
    """List raw files that are missing from data/catalog.yaml (e.g. after an interrupted download)."""
    from meghdristi.data.catalog import untracked_files

    missing = untracked_files()
    typer.echo("\n".join(missing) if missing else "all raw files are cataloged")
    raise typer.Exit(code=1 if missing else 0)


@pipeline_app.command("forecast")
def pipeline_forecast_cmd(
    publish: bool = typer.Option(False, "--publish", help="Write the issue to the database and make it live."),
    reuse: str = typer.Option("", help="Reuse a saved raw fetch (data/interim/forecast/raw_<date>.npz)."),
) -> None:
    """Fetch today's ECMWF, post-process, save; with --publish also write the new live issue to the database."""
    from pathlib import Path

    from meghdristi.pipeline import run_forecast

    result = run_forecast(do_publish=publish, reuse=Path(reuse) if reuse else None)
    typer.echo(result)


if __name__ == "__main__":
    app()
