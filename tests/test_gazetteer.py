"""Gazetteer parsing and the places table builder, offline."""

from __future__ import annotations

import zipfile

import pandas as pd
import pytest

from meghdristi.data import gazetteer as gz


def _row(gid, name, lat, lon, pop, country="IN", alts=""):
    # GeoNames dump: 19 tab-separated columns
    cols = [
        str(gid),
        name,
        name,
        alts,
        str(lat),
        str(lon),
        "P",
        "PPL",
        country,
        "",
        "28",
        "",
        "",
        "",
        str(pop),
        "",
        "",
        "Asia/Kolkata",
        "2020-01-01",
    ]
    return "\t".join(cols)


def _zip(tmp_path, rows):
    path = tmp_path / "cities1000.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("cities1000.txt", "\n".join(rows) + "\n")
    return path


def test_kind_thresholds():
    assert gz.kind_for(4_000_000) == "city"
    assert gz.kind_for(100_000) == "city"
    assert gz.kind_for(99_999) == "town"
    assert gz.kind_for(10_000) == "town"
    assert gz.kind_for(9_999) == "village"
    assert gz.kind_for(0) == "village"


def test_ascii_alternates_drops_other_scripts_repeats_and_the_name_itself():
    alts = "Kolkata,Calcutta,calcutta,কলকাতা,Ca,Kolkota,Калькутта"
    assert gz.ascii_alternates(alts, "Kolkata") == "Calcutta Kolkota"  # "Ca" is too short; names are not repeated


def test_ascii_alternates_is_capped():
    alts = ",".join(f"Name{c}{c}" for c in "abcdefghijklmnopqrstuvwxyz")
    assert len(gz.ascii_alternates(alts, "X").split()) == gz.MAX_ALTERNATES


def test_parse_keeps_only_india(tmp_path):
    rows = [
        _row(1, "Kolkata", 22.56, 88.36, 4_631_392, alts="Calcutta,Kolkata"),
        _row(2, "Dhaka", 23.7, 90.4, 8_000_000, country="BD"),
        _row(3, "Tiny Village", 25.0, 90.0, 0),
    ]
    df = gz.parse(_zip(tmp_path, rows))
    assert list(df["name"]) == ["Kolkata", "Tiny Village"]
    assert list(df["kind"]) == ["city", "village"]
    assert df.loc[0, "alt_names"] == "Calcutta"
    assert df["geoname_id"].is_unique


def test_build_places_dedupes_district_entries_and_drops_towns_outside():
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import box

    from meghdristi.db.geography import build_places

    states = gpd.GeoDataFrame({"state_id": [1], "name": ["Westland"]}, geometry=[box(0, 0, 10, 10)], crs=4326)
    districts = gpd.GeoDataFrame(
        {"district_id": [10, 11], "name": ["Alpha", "Beta"], "state_id": [1, 1]},
        geometry=[box(0, 0, 5, 10), box(5, 0, 10, 10)],
        crs=4326,
    )
    towns = pd.DataFrame(
        {
            "geoname_id": [100, 101],
            "name": ["Alpha", "Faraway"],
            "kind": ["town", "town"],
            "population": [20_000, 15_000],
            "lat": [5.0, 50.0],
            "lon": [2.0, 50.0],
            "alt_names": ["", ""],
        }
    )
    places = build_places(districts, states, towns)
    by_kind = places.groupby("kind")["name"].apply(sorted).to_dict()
    assert by_kind["district"] == ["Beta"]  # Alpha the district is covered by Alpha the town
    assert by_kind["town"] == ["Alpha"]  # Faraway is outside every boundary
    assert by_kind["state"] == ["Westland"]
    town = places[places["kind"] == "town"].iloc[0]
    assert (town["district_id"], town["state_id"]) == (10, 1)
    assert places["alt_names"].eq("").all() or places["alt_names"].notna().all()


def test_web_boundaries_cover_the_claimed_extent():
    """The site's outline must follow India's official depiction (includes Ladakh and the north-west)."""
    import json

    from meghdristi.config import project_root
    from meghdristi.data.boundaries_web import CLAIMED_EXTENT

    path = project_root() / "web" / "public" / "data" / "india-boundaries.json"
    fc = json.loads(path.read_text(encoding="utf-8"))
    outline = next(f for f in fc["features"] if f["properties"]["kind"] == "outline")

    def points(c):
        return [c] if isinstance(c[0], (int, float)) else [p for part in c for p in points(part)]

    pts = points(outline["geometry"]["coordinates"])
    lon_min, lon_max = min(p[0] for p in pts), max(p[0] for p in pts)
    lat_min, lat_max = min(p[1] for p in pts), max(p[1] for p in pts)
    west, south, east, north = CLAIMED_EXTENT
    assert west <= lon_min < 68.5 and 97.0 < lon_max <= east
    assert south <= lat_min < 7.5 and 36.5 < lat_max <= north
    assert sum(f["properties"]["kind"] == "state" for f in fc["features"]) == 36


def test_parse_uses_the_spelling_in_use_and_keeps_the_old_one_searchable(tmp_path):
    rows = [_row(1, "Hugli", 22.9, 88.39, 177_005, alts="Hooghly,Hooghly-Chinsura")]
    df = gz.parse(_zip(tmp_path, rows))
    assert df.loc[0, "name"] == "Hooghly"
    assert df.loc[0, "alt_names"] == "Hugli Hooghly-Chinsura"
