"""Load geography and the mock forecast into Postgres."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from meghdristi.data import gazetteer
from meghdristi.db import geography, mock

if TYPE_CHECKING:
    import psycopg

log = logging.getLogger(__name__)


def _none(v):
    """NaN / NA to None, numpy scalars to Python, for psycopg."""
    if v is None or (not isinstance(v, (list, dict)) and pd.isna(v)):
        return None
    return v.item() if hasattr(v, "item") else v


def _real_issue_count(conn: psycopg.Connection) -> int:
    return conn.execute("select count(*) from forecast_issues where not is_mock").fetchone()[0]  # type: ignore[index]


def seed_geography(conn: psycopg.Connection, *, force: bool = False) -> dict[str, int]:
    """Replace states, districts, cells and places in one transaction.

    Refuses when real (non-mock) forecasts exist unless forced. The reload empties everything that points at the
    geography (district summaries and explanations); forecast issues and their grids are indexed by cell_id and stay.
    """
    if _real_issue_count(conn) and not force:
        raise RuntimeError("real forecasts exist; pass force=True to reload geography under them")

    states = geography.load_states()
    districts = geography.load_districts(states)
    cells = geography.build_cells(districts)
    places = geography.build_places(districts, states, gazetteer.load_gazetteer())
    log.info(
        "prepared %d states, %d districts, %d cells, %d places", len(states), len(districts), len(cells), len(places)
    )

    with conn.transaction():
        conn.execute(
            "truncate forecast_districts, explanations, cells, places, districts, states restart identity cascade"
        )
        with conn.cursor() as cur:
            cur.executemany(
                "insert into states (state_id, slug, name, geom) "
                "values (%s, %s, %s, st_setsrid(st_geomfromwkb(%s), 4326))",
                [(int(r.state_id), r.slug, r.name, bytes(r.geometry.wkb)) for r in states.itertuples()],
            )
            cur.executemany(
                "insert into districts (district_id, slug, name, state_id, census_state, geom) "
                "values (%s, %s, %s, %s, %s, st_setsrid(st_geomfromwkb(%s), 4326))",
                [
                    (int(r.district_id), r.slug, r.name, int(r.state_id), r.census_state, bytes(r.geometry.wkb))
                    for r in districts.itertuples()
                ],
            )
            cur.executemany(
                "insert into cells (cell_id, lat, lon, geom, state_id, district_id, elevation_m, slope_deg, "
                "built_frac, landcover) "
                "values (%s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326), %s, %s, %s, %s, %s, %s)",
                [
                    (
                        int(r.cell_id),
                        float(r.lat),
                        float(r.lon),
                        float(r.lon),
                        float(r.lat),
                        _none(r.state_id),
                        _none(r.district_id),
                        _none(r.elevation_m),
                        _none(r.slope_deg),
                        _none(r.built_frac),
                        json.dumps(r.landcover),
                    )
                    for r in cells.itertuples()
                ],
            )
            _insert_places(cur, places)
    return {"states": len(states), "districts": len(districts), "cells": len(cells), "places": len(places)}


def seed_mock(conn: psycopg.Connection) -> dict[str, int]:
    """Replace the mock forecast issue (and only that) with a fresh one, marked live."""
    cell_rows = conn.execute(
        "select cell_id, lat, lon, coalesce(district_id, -1) from cells order by cell_id"
    ).fetchall()
    if not cell_rows:
        raise RuntimeError("cells table is empty; run the geography seed first")
    ids = np.array([r[0] for r in cell_rows])
    if not (ids == np.arange(len(ids))).all():
        raise RuntimeError("cell_id values must be 0..n-1")
    lat = np.array([r[1] for r in cell_rows], dtype=float)
    lon = np.array([r[2] for r in cell_rows], dtype=float)
    # The database stores real (float32); the website's mock uses the 2-decimal values.
    lat, lon = lat.round(2), lon.round(2)
    cell_district = np.array([r[3] for r in cell_rows])
    points = {
        did: (plat, plon)
        for did, plon, plat in conn.execute(
            "select district_id, st_x(st_pointonsurface(geom)), st_y(st_pointonsurface(geom)) from districts"
        ).fetchall()
    }

    grids = [
        (
            variable,
            lead,
            product,
            mock.pack_int16(mock.values(variable, lat, lon, lead, product), mock.SCALES[variable]),
        )
        for variable in mock.VARIABLES
        for lead in mock.LEADS
        for product in mock.PRODUCTS
    ]
    payloads = mock.district_payloads(lat, lon, cell_district, points)

    with conn.transaction():
        conn.execute("delete from forecast_issues where is_mock")
        issue_id = conn.execute(
            "insert into forecast_issues (issued_at, model_version, status, is_mock) values (%s, %s, 'loading', true) "
            "returning issue_id",
            (mock.MOCK_ISSUE, mock.MOCK_MODEL_VERSION),
        ).fetchone()[0]  # type: ignore[index]
        with conn.cursor() as cur:
            cur.executemany(
                'insert into forecast_grids (issue_id, variable, lead, product, n_cells, scale, "offset", data) '
                "values (%s, %s, %s, %s, %s, %s, 0, %s)",
                [(issue_id, v, ld, p, len(ids), mock.SCALES[v], arr.tobytes()) for v, ld, p, arr in grids],
            )
            cur.executemany(
                "insert into forecast_districts (issue_id, district_id, payload) values (%s, %s, %s)",
                [(issue_id, did, json.dumps(payload)) for did, payload in payloads.items()],
            )
        conn.execute("update forecast_issues set status = 'live', loaded_at = now() where issue_id = %s", (issue_id,))
    return {"issue_id": issue_id, "grids": len(grids), "districts": len(payloads)}


def _insert_places(cur, places: pd.DataFrame) -> None:
    cur.executemany(
        "insert into places (name, kind, state_id, district_id, population, geoname_id, alt_names, source, geom) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326))",
        [
            (
                r.name, r.kind, _none(r.state_id), _none(r.district_id), _none(r.population), _none(r.geoname_id),
                r.alt_names, r.source, float(r.lon), float(r.lat),
            )
            for r in places.itertuples()
        ],
    )  # fmt: skip


def seed_places(conn: psycopg.Connection) -> dict[str, int]:
    """Replace only the search gazetteer; nothing else points at places, so forecasts are untouched."""
    states = geography.load_states()
    districts = geography.load_districts(states)
    places = geography.build_places(districts, states, gazetteer.load_gazetteer())
    # Ids of the existing rows must match what the boundaries say, or the new places would point at wrong districts.
    db_districts = conn.execute("select count(*) from districts").fetchone()[0]  # type: ignore[index]
    if db_districts != len(districts):
        raise RuntimeError(f"database has {db_districts} districts but the boundary files give {len(districts)}")
    with conn.transaction():
        conn.execute("truncate places restart identity")
        with conn.cursor() as cur:
            _insert_places(cur, places)
    return {"places": len(places), **places["kind"].value_counts().to_dict()}
