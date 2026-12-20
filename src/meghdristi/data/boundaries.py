"""Administrative boundaries for India from the DataMeet community repository (github.com/datameet/maps).

Stand-in until Survey of India data is available. The country outline follows India's official external
boundary (including Aksai Chin, Pakistan-occupied Kashmir and the Shaksgam valley); see the dataset READMEs.

Known limits, to state wherever the map is published:
- Districts are Census 2011 (about 640); districts created since then (and Telangana, Ladakh as its own unit)
  are missing, so district totals will not match today's ~780.
- This is community-compiled data, not an official Survey of India release. Replace it with SoI data
  (product OVSF/1M/7) for the public launch, as the 2021 Geospatial Data Guidelines require.

Attribution: DataMeet India community (https://github.com/datameet/maps).
"""

from __future__ import annotations

import logging
from pathlib import Path

from meghdristi.config import data_dir
from meghdristi.data import catalog
from meghdristi.data.http import download

log = logging.getLogger(__name__)

BASE = "https://raw.githubusercontent.com/datameet/maps/master"
LAYERS: dict[str, dict] = {
    "country": {
        "files": ["Country/india-composite.geojson"],
        "licence": "CC0 (DataMeet india-composite; LSIB, Alhasan Systems, Natural Earth sources)",
    },
    "districts": {
        "files": [f"Districts/Census_2011/2011_Dist.{e}" for e in ("shp", "shx", "dbf", "prj")],
        "licence": "CC BY 2.5 India (DataMeet, Census of India 2011 districts)",
    },
    "states": {
        "files": [f"States/Admin2.{e}" for e in ("shp", "shx", "dbf", "prj", "cpg")],
        "licence": "CC BY 4.0 (DataMeet maps repository default licence)",
    },
}


def fetch_boundaries(force: bool = False) -> dict[str, Path]:
    """Download all layers (idempotent) and return the main file of each layer."""
    root = data_dir("raw") / "boundaries" / "datameet"
    main: dict[str, Path] = {}
    for layer, spec in LAYERS.items():
        for rel in spec["files"]:
            dest = root / layer / Path(rel).name
            download(f"{BASE}/{rel}", dest, force=force)
            catalog.record(
                dest,
                source_url=f"{BASE}/{rel}",
                licence=spec["licence"],
                version="datameet master",
                note="stand-in for Survey of India boundaries",
            )
        main[layer] = root / layer / Path(spec["files"][0]).name
    return main


def summarize(paths: dict[str, Path]) -> dict[str, dict]:
    """Feature count, CRS and bounding box of each layer, for a quick sanity check."""
    import geopandas as gpd

    out = {}
    for layer, path in paths.items():
        gdf = gpd.read_file(path)
        out[layer] = {
            "features": len(gdf),
            "crs": str(gdf.crs),
            "bbox": [round(float(v), 2) for v in gdf.total_bounds],
            "columns": [c for c in gdf.columns if c != "geometry"][:8],
        }
    return out
