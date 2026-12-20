"""Command-line entry point: `uv run meghdrishti <command>`."""

from __future__ import annotations

import logging

import typer

app = typer.Typer(help="MeghDrishti pipeline commands.", no_args_is_help=True)
data_app = typer.Typer(help="Download and prepare data.", no_args_is_help=True)
app.add_typer(data_app, name="data")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(message)s")


@data_app.command("indices")
def indices(force: bool = typer.Option(False, help="Re-download even if present.")) -> None:
    """Niño-3.4 and DMI monthly indices."""
    from meghdrishti.data.climate_indices import fetch_indices

    df = fetch_indices(force=force)
    typer.echo(df.tail(3).to_string())


@data_app.command("imd")
def imd_cmd(
    var: str = typer.Argument(..., help="rain | tmax | tmin"),
    start: int = typer.Option(1951, help="First year."),
    end: int = typer.Option(2025, help="Last year."),
) -> None:
    """IMD gridded daily data, one year at a time (resumable)."""
    from meghdrishti.data.imd import fetch_range

    paths = fetch_range(var, start, end)
    typer.echo(f"{len(paths)} yearly files in data/interim/imd/{var}/")


@data_app.command("cells")
def cells_cmd(year: int = typer.Option(2023, help="IMD rainfall year used to derive the land mask.")) -> None:
    """Export the IMD land-cell list to web/data/cells.json (needs `data imd rain` for that year)."""
    from meghdrishti.data.grid import export_cells_json

    typer.echo(str(export_cells_json(year)))


@data_app.command("locations")
def locations_cmd(n: int = typer.Option(500, help="Number of training locations.")) -> None:
    """Sample forecasting locations spread over the IMD land grid -> data/interim/locations.csv."""
    from meghdrishti.data.locations import build_locations

    typer.echo(str(build_locations(n)))


@data_app.command("openmeteo")
def openmeteo_cmd(
    start: str = typer.Option("2024-01", help="First month, YYYY-MM (archive begins 2024-01)."),
    end: str = typer.Option("2025-12", help="Last month, YYYY-MM."),
    limit: int = typer.Option(0, help="Only the first N locations (0 = all); for trial runs."),
) -> None:
    """Archived ECMWF IFS forecasts at leads 0-7 for the sampled locations (resumable, one file per month)."""
    import pandas as pd

    from meghdrishti.config import data_dir
    from meghdrishti.data.openmeteo import fetch_range

    locs = pd.read_csv(data_dir("interim") / "locations.csv")
    if limit:
        locs = locs.head(limit)
    paths = fetch_range(locs, start, end)
    typer.echo(f"{len(paths)} monthly files in data/raw/openmeteo/previous_runs/")


@data_app.command("catalog-check")
def catalog_check_cmd() -> None:
    """List raw files that are missing from data/catalog.yaml (e.g. after an interrupted download)."""
    from meghdrishti.data.catalog import untracked_files

    missing = untracked_files()
    typer.echo("\n".join(missing) if missing else "all raw files are cataloged")
    raise typer.Exit(code=1 if missing else 0)


if __name__ == "__main__":
    app()
