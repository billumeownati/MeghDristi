"""Gazetteer of Indian towns and villages from GeoNames, for place search on the website.

Source: GeoNames `cities1000` (all places with at least 1,000 people, plus administrative seats), filtered to
country code IN. Licence CC BY 4.0: credit "GeoNames (geonames.org)" wherever search results are shown.
"""

from __future__ import annotations

import io
import logging
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

from meghdristi.config import data_dir
from meghdristi.data import catalog
from meghdristi.data.http import download

log = logging.getLogger(__name__)

URL = "https://download.geonames.org/export/dump/cities1000.zip"
LICENCE = "CC BY 4.0 (GeoNames, geonames.org)"
COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "lat", "lon", "feature_class", "feature_code",
    "country", "cc2", "admin1", "admin2", "admin3", "admin4", "population", "elevation", "dem", "timezone",
    "modified",
]  # fmt: skip
CITY_MIN = 100_000
TOWN_MIN = 10_000
MAX_ALTERNATES = 16
# GeoNames' romanisation where another spelling is the one in use; the GeoNames one stays searchable.
SPELLINGS = {"Hugli": "Hooghly"}


def fetch(force: bool = False) -> Path:
    dest = data_dir("raw") / "gazetteer" / "geonames" / "cities1000.zip"
    download(URL, dest, force=force, timeout=120.0)
    catalog.record(dest, source_url=URL, licence=LICENCE, version="GeoNames dump", note="place search gazetteer")
    return dest


def kind_for(population: float) -> str:
    """city (100,000 or more), town (10,000 or more), otherwise village."""
    if population >= CITY_MIN:
        return "city"
    return "town" if population >= TOWN_MIN else "village"


def ascii_alternates(raw: str, name: str, limit: int = MAX_ALTERNATES) -> str:
    """Space-joined plain-ASCII alternate names (other scripts dropped), without the name itself or repeats."""
    seen = {_norm(name)}
    out: list[str] = []
    for alt in (raw or "").split(","):
        alt = alt.strip()
        if not alt or not alt.isascii() or len(alt) < 3:
            continue
        key = _norm(alt)
        if key in seen:
            continue
        seen.add(key)
        out.append(alt)
        if len(out) >= limit:
            break
    return " ".join(out)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def parse(zip_path: Path) -> pd.DataFrame:
    """Indian places as a frame: geoname_id, name, kind, population, lat, lon, alt_names."""
    with zipfile.ZipFile(zip_path) as z, z.open("cities1000.txt") as fh:
        raw = pd.read_csv(
            io.TextIOWrapper(fh, encoding="utf-8"),
            sep="\t",
            header=None,
            names=COLUMNS,
            dtype={"cc2": str, "admin1": str, "admin2": str, "admin3": str, "admin4": str},
            keep_default_na=False,
            na_values=[""],
            quoting=3,
        )
    india = raw[raw["country"] == "IN"].copy()
    population = india["population"].fillna(0).astype(int)
    source_names = india["asciiname"].fillna(india["name"]).astype(str).str.strip()
    out = pd.DataFrame(
        {
            "geoname_id": india["geonameid"].astype(int).to_numpy(),
            "name": source_names.replace(SPELLINGS).to_numpy(),
            "kind": [kind_for(p) for p in population],
            "population": population.to_numpy(),
            "lat": india["lat"].astype(float).round(5).to_numpy(),
            "lon": india["lon"].astype(float).round(5).to_numpy(),
        }
    )
    out["alt_names"] = [
        ascii_alternates(alts if source == nm else f"{source},{alts}", nm)
        for alts, source, nm in zip(india["alternatenames"].fillna(""), source_names, out["name"], strict=True)
    ]
    out = out[out["name"].str.len() > 0]
    return out.sort_values("geoname_id").reset_index(drop=True)


def load_gazetteer(force: bool = False) -> pd.DataFrame:
    return parse(fetch(force=force))
