"""Offline checks for the database layer: SQL parses, loaders prepare consistent data, mock matches the website."""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest

from meghdristi.config import project_root
from meghdristi.db import mock
from meghdristi.db.geography import as_multipolygon, assign_polygon_id, slugify
from meghdristi.db.migrate import GRANTS_FILE, Migration, migration_files

pglast = pytest.importorskip("pglast")

BLUEPRINT_TABLES = {
    "cells", "districts", "states", "places", "forecast_issues", "forecast_grids", "forecast_districts",
    "explanations", "verification", "analysis_layers", "model_registry",
}  # fmt: skip


def test_migrations_are_named_and_ordered():
    files = migration_files()
    assert [m.version for m in files] == sorted(m.version for m in files)
    assert files[0].version == "0001"


def test_every_sql_file_parses_as_postgres():
    for path in [*(m.path for m in migration_files()), GRANTS_FILE]:
        assert pglast.parse_sql(path.read_text(encoding="utf-8")), path.name


def test_blueprint_tables_are_defined():
    created = set(re.findall(r"create table (\w+)", (migration_files()[0].sql), flags=re.I))
    assert created >= BLUEPRINT_TABLES


def test_checksum_changes_with_content(tmp_path):
    f = tmp_path / "0001_x.sql"
    f.write_text("select 1;", encoding="utf-8")
    first = Migration("0001", f).checksum
    f.write_text("select 2;", encoding="utf-8")
    assert Migration("0001", f).checksum != first


def test_checksum_ignores_line_endings(tmp_path):
    f = tmp_path / "0001_x.sql"
    f.write_bytes(b"select 1;\nselect 2;\n")
    lf = Migration("0001", f).checksum
    f.write_bytes(b"select 1;\r\nselect 2;\r\n")
    assert Migration("0001", f).checksum == lf


def test_bad_migration_name_is_rejected(tmp_path):
    (tmp_path / "init.sql").write_text("select 1;", encoding="utf-8")
    with pytest.raises(ValueError):
        migration_files(tmp_path)


def test_slugify():
    assert slugify("Andaman & Nicobar") == "andaman-and-nicobar"
    assert slugify("Bilaspur-Himachal Pradesh") == "bilaspur-himachal-pradesh"
    assert slugify("Dādra") == "dadra"


def test_as_multipolygon_repairs_bow_tie_and_simplifies():
    pytest.importorskip("shapely")
    from shapely.geometry import Polygon

    bow_tie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
    out = as_multipolygon(bow_tie)
    assert out.geom_type == "MultiPolygon" and out.is_valid and out.area > 0


def test_assign_polygon_id_inside_nearest_and_far():
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point, box

    polys = gpd.GeoDataFrame({"pid": [1, 2]}, geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)], crs=4326)
    pts = gpd.GeoDataFrame(
        geometry=[Point(0.5, 0.5), Point(1.5, 0.5), Point(1.1, 1.1), Point(10, 10)], crs=4326
    )  # inside 1, inside 2, just outside (nearest 2), far away
    got = assign_polygon_id(pts, polys, "pid")
    assert got.tolist()[:3] == [1, 2, 2]
    assert pd.isna(got.iloc[3])


def test_pack_and_unpack_int16():
    raw = mock.pack_int16(np.array([1.006, -0.5, np.nan, 2.5]), 0.01)
    assert raw.dtype == np.dtype("<i2")
    assert raw.tolist() == [101, -50, -32768, 250]
    back = mock.unpack_int16(raw, 0.01)
    assert np.isnan(back[2]) and back[3] == pytest.approx(2.5)
    # halves round up like JavaScript's Math.round
    assert mock.pack_int16(np.array([0.5, 1.5, 2.5]), 1.0).tolist() == [1, 2, 3]


def _web_cells():
    d = json.loads((project_root() / "web" / "data" / "cells.json").read_text(encoding="utf-8"))
    return np.array(d["lat"]), np.array(d["lon"])


def test_mock_matches_the_live_website_values():
    """Values taken from https://meghdristi-ten.vercel.app/api/grid/... (the TypeScript mock)."""
    lat, lon = _web_cells()
    tmax = mock.pack_int16(mock.values("tmax", lat, lon, 3, "ml_p50"), mock.SCALES["tmax"])
    assert tmax[:6].tolist() == [4525, 4504, 4484, 4462, 4546, 4526]
    assert tmax[2000:2004].tolist() == [3799, 3818, 3836, 3927]
    assert tmax[-3:].tolist() == [3145, 3137, 3126]
    rain = mock.pack_int16(mock.values("rain", lat, lon, 5, "ecmwf_raw"), mock.SCALES["rain"])
    assert rain[:4].tolist() == [0, 0, 0, 0]
    assert rain[2000:2004].tolist() == [97, 89, 80, 0]


def test_bands_are_ordered_for_every_variable_and_lead():
    lat, lon = _web_cells()
    for variable in mock.VARIABLES:
        for lead in mock.LEADS:
            p10, p50, p90 = (mock.values(variable, lat, lon, lead, p) for p in ("ml_p10", "ml_p50", "ml_p90"))
            assert (p10 <= p50 + 1e-9).all() and (p50 <= p90 + 1e-9).all(), (variable, lead)


def test_district_payloads_use_cells_inside_else_nearest():
    lat = np.array([10.0, 10.0, 20.0])
    lon = np.array([75.0, 76.0, 80.0])
    cell_district = np.array([7, 7, -1])
    out = mock.district_payloads(lat, lon, cell_district, {7: (10.0, 75.5), 8: (19.9, 80.1)})
    assert set(out) == {7, 8}
    for payload in out.values():
        assert set(payload) == set(mock.VARIABLES)
        assert [row["lead"] for row in payload["tmax"]] == list(mock.LEADS)
    both = mock.values("tmax", lat, lon, 1, "ml_p50")
    assert out[7]["tmax"][0]["p50"] == pytest.approx(round(float(both[:2].mean()), 2))
    assert out[8]["tmax"][0]["p50"] == pytest.approx(round(float(both[2]), 2))  # no cell inside: nearest cell
