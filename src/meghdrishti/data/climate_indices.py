"""ENSO (Niño-3.4) and IOD (DMI) monthly indices from NOAA PSL.

Both files are plain text: one row per year, 12 monthly values, trailing footer lines.
Missing values are encoded as -99.99 (Niño-3.4) or -9999 (DMI).
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from meghdrishti.config import data_dir
from meghdrishti.data import catalog
from meghdrishti.data.http import download

log = logging.getLogger(__name__)

SOURCES = {
    "nino34": "https://psl.noaa.gov/data/timeseries/month/data/nino34.long.anom.data",
    "dmi": "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data",
}
MISSING_BELOW = -99.0  # anything at or below this is a fill value
LICENCE = "NOAA PSL, public domain; cite HadISST1.1 (Rayner et al. 2003)"


def parse_psl_monthly(text: str, name: str) -> pd.Series:
    """Parse a PSL year-by-12-months table into a monthly Series indexed by month start."""
    rows: dict[pd.Timestamp, float] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 13:
            continue
        try:
            year = int(parts[0])
            values = [float(p) for p in parts[1:]]
        except ValueError:
            continue
        if not 1800 <= year <= 2200:
            continue
        for month, v in enumerate(values, start=1):
            rows[pd.Timestamp(year=year, month=month, day=1)] = float("nan") if v <= MISSING_BELOW else v
    if not rows:
        raise ValueError(f"no data rows found for {name}")
    return pd.Series(rows, name=name).sort_index().dropna()


def fetch_indices(force: bool = False) -> pd.DataFrame:
    """Download both indices (idempotent), catalog them and return a monthly DataFrame."""
    raw = data_dir("raw") / "indices"
    series = []
    for name, url in SOURCES.items():
        path: Path = download(url, raw / f"{name}.txt", force=force)
        catalog.record(path, source_url=url, licence=LICENCE, version="HadISST1.1")
        series.append(parse_psl_monthly(path.read_text(encoding="utf-8", errors="replace"), name))
    df = pd.concat(series, axis=1).sort_index()
    df.index.name = "month"
    out = data_dir("interim") / "climate_indices.csv"
    df.to_csv(out)
    log.info("wrote %s (%d months, %s to %s)", out, len(df), df.index.min().date(), df.index.max().date())
    return df
