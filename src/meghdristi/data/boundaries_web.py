"""Simplified India outline and state lines for the website, drawn by our own code (no third-party basemap).

Source: the DataMeet files in `data/raw/boundaries/datameet` (community-made; the composite outline follows India's
official claim, extent 68.1-97.4 E, 6.7-37.1 N). They are a stand-in for Survey of India data and are credited on the
site. Output is `web/public/data/india-boundaries.json`: a GeoJSON FeatureCollection with one `outline` feature (the
country, drawn thick) and one `state` feature per state (drawn thin).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from meghdristi.config import data_dir, project_root
from meghdristi.db import geography

log = logging.getLogger(__name__)

TOLERANCE_DEG = 0.01  # ~1 km: invisible at the site's maximum zoom of 9 on a 1-degree grid
PRECISION = 3  # decimal places of a degree (~110 m)
# The claimed extent the outline must cover; a test guards it so a wrong source file cannot slip in silently.
CLAIMED_EXTENT = (68.0, 6.7, 97.5, 37.2)


def _rounded(coords, nd: int = PRECISION):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], nd), round(coords[1], nd)]
    return [_rounded(c, nd) for c in coords]


def _feature(kind: str, name: str, geom) -> dict:
    mapping = geom.__geo_interface__
    return {
        "type": "Feature",
        "properties": {"kind": kind, "name": name},
        "geometry": {"type": mapping["type"], "coordinates": _rounded(mapping["coordinates"])},
    }


def build_boundaries() -> dict:
    import geopandas as gpd

    states = geography.load_states()
    country = gpd.read_file(data_dir("raw") / "boundaries" / "datameet" / "country" / "india-composite.geojson")
    outline = country.geometry.union_all().simplify(TOLERANCE_DEG, preserve_topology=True)
    feats = [_feature("outline", "India", outline)]
    for row in states.sort_values("name").itertuples():
        feats.append(_feature("state", row.name, row.geometry.simplify(TOLERANCE_DEG, preserve_topology=True)))
    return {"type": "FeatureCollection", "features": feats}


def write_boundaries(out: Path | None = None) -> Path:
    out = out or project_root() / "web" / "public" / "data" / "india-boundaries.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    fc = build_boundaries()
    out.write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8")
    log.info("wrote %s (%.0f KB, %d features)", out, out.stat().st_size / 1024, len(fc["features"]))
    return out
