"""State and district boundaries of India: Survey of India data, from the National Water Data Portal.

https://nwdp.nwic.gov.in/dataset/state-boundary and /dataset/district-boundary (National Water Informatics Centre,
Ministry of Jal Shakti). Every record names Survey of India as its source agency. The portal's copyright policy allows
free reproduction when the source is acknowledged.

Known limits, to state wherever district figures are used:
- 733 districts. Some later splits are missing (Andhra Pradesh still has 13 districts, Ladakh 2).
- The file has spelling mistakes; the plain ones are corrected here.
- Some polygons are invalid as published and are repaired on reading.

Attribution: Survey of India, via the National Water Data Portal.
"""

from __future__ import annotations

import logging
import shutil
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from meghdristi.config import data_dir
from meghdristi.data import catalog
from meghdristi.data.http import download

if TYPE_CHECKING:
    import geopandas as gpd

log = logging.getLogger(__name__)

PORTAL = "https://nwdp.nwic.gov.in/dataset"
SOURCE_AGENCY = "Survey of India (SOI)"
LICENCE = "Survey of India data; National Water Data Portal copyright policy: free reuse with the source acknowledged"
LAYERS: dict[str, dict[str, str]] = {
    "states": {
        "url": f"{PORTAL}/dd960900-34cc-4486-a95c-83200d2f2c7b/resource/f039e721-132c-4a24-9e5e-07af03064b4d"
        "/download/state_nwic_geojson.zip",
        "zip": "state/state_nwic_geojson.zip",
        "member": "state_NWIC.GeoJSON",
    },
    "districts": {
        "url": f"{PORTAL}/6c1af675-1dec-4927-882c-c1ba9d73f76b/resource/8d9aa2e9-9806-4f26-a4ac-48ba21e9b96d"
        "/download/district_nwic_geojson.zip",
        "zip": "district/district_nwic_geojson.zip",
        "member": "district_nwic.GeoJSON",
    },
}
STATE_NAMES = {
    "Andaman & Nicobar Island": "Andaman & Nicobar",
    "Arunanchal Pradesh": "Arunachal Pradesh",
    "Dadra & Nagar Havelli and Daman & Diu": "Dadra and Nagar Haveli and Daman and Diu",
}
DISTRICT_NAMES = {
    "24 Paraganas North": "North 24 Parganas",
    "24 Paraganas South": "South 24 Parganas",
    "Coochbehar": "Cooch Behar",
    "Dinajpur Dakshin": "Dakshin Dinajpur",
    "Dinajpur Uttar": "Uttar Dinajpur",
    "Kushi Nagar": "Kushinagar",
    "Lakshadweep District": "Lakshadweep",
    "Medinipur East": "Purba Medinipur",
    "Medinipur West": "Paschim Medinipur",
    "Rudra Prayag": "Rudraprayag",
    "Spsr Nellore": "Nellore",
    "Udam Singh Nagar": "Udham Singh Nagar",
    "Uttar Kashi": "Uttarkashi",
    "Visakhapatanam": "Visakhapatnam",
}


def layer_path(layer: str) -> Path:
    """Where the unpacked GeoJSON of a layer lives."""
    spec = LAYERS[layer]
    return data_dir("raw") / "boundaries" / "nwdp" / Path(spec["zip"]).parent / "unpacked" / spec["member"]


def fetch_boundaries(force: bool = False) -> dict[str, Path]:
    """Download and unpack both layers (idempotent) and return the GeoJSON of each."""
    root = data_dir("raw") / "boundaries" / "nwdp"
    out: dict[str, Path] = {}
    for layer, spec in LAYERS.items():
        archive = download(spec["url"], root / spec["zip"], force=force)
        target = layer_path(layer)
        if force or not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            # One expected member, copied to a path we chose: nothing else in the archive is written anywhere.
            with zipfile.ZipFile(archive) as z, z.open(spec["member"]) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        catalog.record(archive, source_url=spec["url"], licence=LICENCE, note=f"Survey of India {layer}")
        out[layer] = target
    return out


def read_layer(layer: str) -> gpd.GeoDataFrame:
    """One layer in longitude/latitude with valid geometry. Refuses a file that is not Survey of India data."""
    import geopandas as gpd
    from shapely import make_valid

    frame = gpd.read_file(layer_path(layer)).to_crs(4326)
    agencies = set(frame["src_agency"])
    if agencies != {SOURCE_AGENCY}:
        raise ValueError(f"{layer}: expected only Survey of India records, found {sorted(map(str, agencies))}")
    frame["geometry"] = [make_valid(g) for g in frame.geometry]
    return frame


def summarize(paths: dict[str, Path]) -> dict[str, dict]:
    """Feature count and bounding box of each layer, for a quick sanity check."""
    out = {}
    for layer in paths:
        frame = read_layer(layer)
        out[layer] = {"features": len(frame), "bbox": [round(float(v), 2) for v in frame.total_bounds]}
    return out
