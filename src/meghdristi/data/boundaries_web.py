"""Simplified India outline and state lines for the website, drawn by our own code (no third-party basemap).

Source: the Survey of India state polygons from the National Water Data Portal (see `boundaries.py`). The outline is
their union. Output is `web/public/data/india-boundaries.json`: a GeoJSON FeatureCollection with one `outline` feature
(the country, drawn thick) and one `state` feature per state (drawn thin).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from meghdristi.config import project_root
from meghdristi.db import geography

log = logging.getLogger(__name__)

TOLERANCE_DEG = 0.01  # ~1 km: invisible at the site's maximum zoom of 9 on a 1-degree grid
PRECISION = 3  # decimal places of a degree (~110 m)
MIN_PART_KM2 = 1.0  # smaller specks of the union are not worth their bytes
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


def outline_of(shapes):
    """The country as the union of its states, without the slivers that neighbouring polygons leave between them."""
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union

    merged = unary_union(list(shapes))
    parts = [Polygon(p.exterior) for p in geography._polygons(merged)]  # India has no holes: they are gaps
    parts.sort(key=lambda p: p.area, reverse=True)
    main = parts[0]
    # 1 square degree is about 11,000 km2 at these latitudes.
    islands = [p for p in parts[1:] if p.area * 11_000 >= MIN_PART_KM2 and not main.contains(p)]
    return MultiPolygon([main, *islands])


def build_boundaries() -> dict:
    from meghdristi.data.boundaries import STATE_NAMES, read_layer

    states = read_layer("states")
    states["name"] = states["state_name"].replace(STATE_NAMES)
    # Unite the unsimplified polygons: simplifying first would open gaps along every shared border.
    outline = outline_of(states.geometry).simplify(TOLERANCE_DEG, preserve_topology=True)
    feats = [_feature("outline", "India", outline)]
    for row in states.sort_values("name").itertuples():
        shape = geography.as_multipolygon(row.geometry, simplify=TOLERANCE_DEG)
        feats.append(_feature("state", row.name, shape))
    return {"type": "FeatureCollection", "features": feats}


def write_boundaries(out: Path | None = None) -> Path:
    out = out or project_root() / "web" / "public" / "data" / "india-boundaries.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    fc = build_boundaries()
    out.write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8")
    log.info("wrote %s (%.0f KB, %d features)", out, out.stat().st_size / 1024, len(fc["features"]))
    return out
