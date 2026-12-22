"""Build the geography tables (states, districts, cells, places) from the boundary and static-feature files.

Everything here is pure data preparation and runs without a database; `seed.py` writes the results to Postgres.
"""

from __future__ import annotations

import re
import unicodedata
import warnings
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from meghdristi.config import data_dir

if TYPE_CHECKING:
    import geopandas as gpd

# Simplification tolerance in degrees (about 300 m): keeps all districts visible and the database small.
SIMPLIFY_DEG = 0.003
# A cell centre or district point just outside the outline (coast, border) is attached to the nearest polygon
# when it is closer than this many degrees (about 30 km).
NEAREST_MAX_DEG = 0.3
LANDCOVER_COLUMNS = {
    "tree": "lc_tree",
    "shrub": "lc_shrub",
    "grass": "lc_grass",
    "crop": "lc_crop",
    "built": "lc_built",
    "bare": "lc_bare",
    "snow": "lc_snow",
    "water": "lc_water",
    "wetland": "lc_wetland",
    "mangrove": "lc_mangrove",
    "moss": "lc_moss",
}


def slugify(text: str) -> str:
    """ASCII, lower case, words joined by single hyphens; '&' reads as 'and'."""
    text = unicodedata.normalize("NFKD", text.replace("&", " and ")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _polygons(geom) -> list:
    """Every Polygon inside any geometry (lines and points are dropped)."""
    if geom.geom_type == "Polygon":
        return [geom]
    return [p for part in getattr(geom, "geoms", []) for p in _polygons(part)]


def as_multipolygon(geom, simplify: float = SIMPLIFY_DEG):
    """Repair, simplify and return a MultiPolygon (the column type), dropping any stray lines or points."""
    from shapely import make_valid
    from shapely.geometry import MultiPolygon

    polys = _polygons(make_valid(geom))
    if not polys:
        raise ValueError("geometry has no polygon part")
    multi = MultiPolygon(polys)
    if simplify:
        simpler = _polygons(make_valid(multi.simplify(simplify, preserve_topology=True)))
        if simpler:
            multi = MultiPolygon(simpler)
    return multi


def assign_polygon_id(
    points: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, column: str, max_deg: float = NEAREST_MAX_DEG
) -> pd.Series:
    """For each point, `column` of the polygon containing it, else of the nearest polygon within `max_deg` degrees.

    Returns a nullable Int64 series indexed like `points`; points far from every polygon stay NA.
    """
    import geopandas as gpd

    inside = gpd.sjoin(points[["geometry"]], polygons[[column, "geometry"]], how="left", predicate="within")
    result = inside[~inside.index.duplicated()][column].astype("Float64")
    missing = result.index[result.isna()]
    if len(missing):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)  # distances in degrees are intended here
            near = gpd.sjoin_nearest(
                points.loc[missing, ["geometry"]],
                polygons[[column, "geometry"]],
                how="left",
                max_distance=max_deg,
            )
        near = near[~near.index.duplicated()][column].astype("Float64")
        result.loc[missing] = near.reindex(missing)
    return result.round().astype("Int64")


def load_states() -> gpd.GeoDataFrame:
    """The 36 states and union territories. state_id is 1..36 in name order."""
    import geopandas as gpd

    from meghdristi.data.boundaries import STATE_NAMES, read_layer

    raw = read_layer("states")
    raw["name"] = raw["state_name"].replace(STATE_NAMES)
    raw = raw.sort_values("name").reset_index(drop=True)
    return gpd.GeoDataFrame(
        {
            "state_id": np.arange(1, len(raw) + 1),
            "slug": [slugify(n) for n in raw["name"]],
            "name": raw["name"].to_numpy(),
        },
        geometry=[as_multipolygon(g) for g in raw.geometry],
        crs=4326,
    )


def district_ids(codes: pd.Series) -> np.ndarray:
    """Local Government Directory codes as integers. Districts with no code of their own (999, shared by those in
    Pakistan-administered Kashmir) are numbered from 1000 in the order given."""
    ids = codes.astype(int).to_numpy().copy()
    uncoded = ids == 999
    ids[uncoded] = 1000 + np.arange(int(uncoded.sum()))
    if len(set(ids)) != len(ids):
        raise ValueError("district codes repeat")
    return ids


def load_districts(states: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Survey of India's districts, each in the state its record names.

    Slugs are "<district>-<state>" because district names repeat across states.
    """
    import geopandas as gpd

    from meghdristi.data.boundaries import DISTRICT_NAMES, STATE_NAMES, read_layer

    raw = read_layer("districts")
    raw["name"] = raw["district"].str.strip().replace(DISTRICT_NAMES)
    raw["state"] = raw["state_name"].replace(STATE_NAMES)
    raw = raw.sort_values(["state", "name"]).reset_index(drop=True)
    state_id = raw["state"].map(states.set_index("name")["state_id"])
    if state_id.isna().any():
        raise ValueError(f"districts in unknown states: {sorted(set(raw['state'][state_id.isna()]))}")
    return gpd.GeoDataFrame(
        {
            "district_id": district_ids(raw["dtcode"]),
            "slug": [slugify(f"{d}-{s}") for d, s in zip(raw["name"], raw["state"], strict=True)],
            "name": raw["name"].to_numpy(),
            "state_id": state_id.astype(int).to_numpy(),
            # The column keeps its first name; it holds the state as the boundary file spells it.
            "census_state": raw["state_name"].to_numpy(),
        },
        geometry=[as_multipolygon(g) for g in raw.geometry],
        crs=4326,
    )


def build_cells(districts: gpd.GeoDataFrame) -> pd.DataFrame:
    """One row per land cell from static_features.parquet, with its district and state."""
    import geopandas as gpd

    feats = pd.read_parquet(data_dir("interim") / "static_features.parquet").sort_values("cell_id")
    if not (feats["cell_id"].to_numpy() == np.arange(len(feats))).all():
        raise ValueError("cell_id must be 0..n-1 in grid order")
    points = gpd.GeoDataFrame(geometry=gpd.points_from_xy(feats["lon"], feats["lat"]), index=feats.index, crs=4326)
    district_id = assign_polygon_id(points, districts, "district_id")
    state_of = districts.set_index("district_id")["state_id"]
    out = pd.DataFrame(
        {
            "cell_id": feats["cell_id"].astype(int),
            "lat": feats["lat"].round(2),
            "lon": feats["lon"].round(2),
            "district_id": district_id,
            "state_id": district_id.map(state_of).astype("Int64"),
            "elevation_m": feats["elev_mean"],
            "slope_deg": feats["slope_mean"],
            "built_frac": feats["ghsl_built_frac"],
        }
    )
    out["landcover"] = [
        {name: round(float(row[col]), 4) for name, col in LANDCOVER_COLUMNS.items() if pd.notna(row[col])}
        for _, row in feats.iterrows()
    ]
    return out.reset_index(drop=True)


def build_places(
    districts: gpd.GeoDataFrame, states: gpd.GeoDataFrame | None = None, gazetteer: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Search gazetteer: every district and state at an inner point, plus GeoNames towns when given.

    A town gets its district and state from the boundary it falls in (or the nearest within 30 km); towns outside
    every boundary are dropped. A district entry is skipped when a town of the same name exists in the same state
    (Kolkata the district and Kolkata the city are one search hit, the city).
    """
    import geopandas as gpd

    columns = [
        "name",
        "kind",
        "state_id",
        "district_id",
        "population",
        "geoname_id",
        "alt_names",
        "source",
        "lon",
        "lat",
    ]
    points = districts.geometry.representative_point()
    frames = [
        pd.DataFrame(
            {
                "name": districts["name"].to_numpy(),
                "kind": "district",
                "state_id": districts["state_id"].to_numpy(),
                "district_id": districts["district_id"].to_numpy(),
                "source": "soi-districts",
                "lon": points.x.to_numpy(),
                "lat": points.y.to_numpy(),
            }
        )
    ]
    if states is not None:
        sp = states.geometry.representative_point()
        frames.append(
            pd.DataFrame(
                {
                    "name": states["name"].to_numpy(),
                    "kind": "state",
                    "state_id": states["state_id"].to_numpy(),
                    "source": "soi-states",
                    "lon": sp.x.to_numpy(),
                    "lat": sp.y.to_numpy(),
                }
            )
        )
    if gazetteer is not None and len(gazetteer):
        pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(gazetteer["lon"], gazetteer["lat"]), crs=4326)
        pts.index = gazetteer.index
        district_id = assign_polygon_id(pts, districts, "district_id")
        state_of = districts.set_index("district_id")["state_id"]
        towns = gazetteer.assign(
            district_id=district_id, state_id=district_id.map(state_of).astype("Int64"), source="geonames"
        )
        towns = towns[towns["state_id"].notna()]
        taken = {(int(st), _key(nm)) for st, nm in zip(towns["state_id"], towns["name"], strict=True)}
        keep = [
            (int(st), _key(nm)) not in taken for st, nm in zip(frames[0]["state_id"], frames[0]["name"], strict=True)
        ]
        frames[0] = frames[0][keep]
        frames.append(towns)
    out = pd.concat(frames, ignore_index=True)
    for col in columns:
        if col not in out:
            out[col] = None
    out["alt_names"] = out["alt_names"].fillna("")
    return out[columns]


def _key(name: str) -> str:
    return slugify(name)
