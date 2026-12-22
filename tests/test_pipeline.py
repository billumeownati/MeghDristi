"""The daily forecast job: aggregation, safety checks, packing and the link between bundle and website cells."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from meghdristi import pipeline, risk
from meghdristi.config import project_root
from meghdristi.data import openmeteo_live as live
from meghdristi.db import mock


def _hourly(days: int = 3, drop_last_hours: int = 0) -> dict[str, list]:
    t = pd.date_range("2026-12-21", periods=days * 24, freq="h")
    n = len(t)
    temp = np.sin(np.arange(n) / 24 * 2 * np.pi) * 5 + 20
    out = {
        "time": [x.strftime("%Y-%m-%dT%H:%M") for x in t],
        "temperature_2m": temp.tolist(),
        "precipitation": [0.5] * n,
        "relative_humidity_2m": [60.0] * n,
        "wind_speed_10m": [18.0] * n,
        "pressure_msl": [1010.0] * n,
    }
    if drop_last_hours:
        out["temperature_2m"][-drop_last_hours:] = [None] * drop_last_hours
    return out


def test_hourly_to_days_aggregates_like_the_training_archive():
    dates, v = live.hourly_to_days(_hourly())
    assert len(dates) == 3 and dates[0] == pd.Timestamp("2026-12-21")
    assert v["rain"] == pytest.approx([12.0] * 3)  # 24 x 0.5 mm
    assert v["rh"] == pytest.approx([60.0] * 3) and v["mslp"] == pytest.approx([1010.0] * 3)
    assert v["tmax"][0] > v["tmin"][0]
    assert v["tmax"][0] == pytest.approx(25.0, abs=0.2) and v["tmin"][0] == pytest.approx(15.0, abs=0.2)


def test_incomplete_days_become_nan_not_partial_values():
    _, v = live.hourly_to_days(_hourly(drop_last_hours=5))
    assert np.isnan(v["tmax"][2]) and np.isnan(v["tmin"][2])  # the last day lacks 5 temperature hours
    assert np.isfinite(v["tmax"][:2]).all()
    assert np.isfinite(v["rain"][2])  # precipitation for that day is complete


def test_display_units_convert_wind_only():
    assert live.to_display("wind", np.array([36.0])) == pytest.approx([10.0])
    assert live.to_display("tmax", np.array([36.0])) == pytest.approx([36.0])


def _good_grids(n=50):
    g = {}
    for lead in pipeline.LEADS:
        for var in live.VARIABLES:
            g[(var, lead, "ecmwf_raw")] = np.linspace(1, 2, n)
        for var in ("tmax", "tmin", "rain"):
            for k, p in enumerate((10, 50, 90)):
                g[(var, lead, f"ml_p{p}")] = np.linspace(1, 2, n) + k
    return g


def test_check_grids_accepts_good_and_rejects_crossing_quantiles_or_missing_cells():
    good = _good_grids()
    pipeline.check_grids(good, 50)
    crossing = _good_grids()
    crossing[("tmax", 3, "ml_p10")] = crossing[("tmax", 3, "ml_p90")] + 1
    with pytest.raises(RuntimeError, match="cross"):
        pipeline.check_grids(crossing, 50)
    holes = _good_grids()
    holes[("rain", 2, "ml_p50")] = np.where(np.arange(50) < 10, np.nan, 1.0)
    with pytest.raises(RuntimeError, match="cells have a value"):
        pipeline.check_grids(holes, 50)
    with pytest.raises(RuntimeError, match="wrong shape"):
        pipeline.check_grids(good, 49)


def test_pack_uses_the_website_scale_and_marks_missing():
    g = _good_grids()
    g[("tmax", 1, "ml_p50")] = np.array([30.126, np.nan] + [31.0] * 48)
    packed = {(v, ld, p): arr for v, ld, p, _s, arr in pipeline.pack(g)}
    arr = packed[("tmax", 1, "ml_p50")]
    assert arr.dtype == np.dtype("<i2") and arr[0] == 3013 and arr[1] == mock.MISSING
    assert len(packed) == len(g)


def test_bundle_cells_are_the_website_cells_in_the_same_order():
    st = np.load(project_root() / "models" / "operational" / "cell_static.npz")
    cells = json.loads((project_root() / "web" / "data" / "cells.json").read_text(encoding="utf-8"))
    np.testing.assert_allclose(st["lat"], cells["lat"], atol=0.006)
    np.testing.assert_allclose(st["lon"], cells["lon"], atol=0.006)


def test_operational_climatology_matches_the_research_climatology():
    pytest.importorskip("lightgbm")
    from meghdristi.models import baselines as B
    from meghdristi.models.operational import OperationalModels

    rng = np.random.default_rng(0)
    dates = pd.date_range("2000-01-01", "2010-12-31")
    season = 20 + 8 * np.sin(2 * np.pi * np.asarray(dates.dayofyear) / 365.25)
    obs = season[:, None] + rng.normal(0, 1, (len(dates), 3))
    clim = B.Climatology(3).fit(obs, dates)
    m = OperationalModels.__new__(OperationalModels)
    m.meta, m.beta = {"harmonics": {"tmax": 3}}, {"tmax": clim.beta}
    day = pd.Timestamp("2026-07-15")
    np.testing.assert_allclose(m.climatology("tmax", day), clim.predict(pd.DatetimeIndex([day]))[0], atol=1e-4)


def test_models_bundle_predicts_ordered_quantiles_on_a_summer_day():
    pytest.importorskip("lightgbm")
    from meghdristi.models.operational import OperationalModels

    m = OperationalModels()
    n = len(m.lat)
    ecmwf = {
        "tmax": np.full(n, 36.0), "tmin": np.full(n, 25.0), "rain": np.full(n, 2.0),
        "rh": np.full(n, 60.0), "wind": np.full(n, 10.0), "mslp": np.full(n, 1005.0),
    }  # fmt: skip
    q = m.predict("tmax", 3, pd.Timestamp("2026-05-20"), ecmwf)
    ok = np.isfinite(q).all(axis=0)
    assert 0.75 < ok.mean() < 0.95 and (np.diff(q[:, ok], axis=0) >= 0).all()
    assert 25 < np.nanmedian(q[1]) < 45
    # no MeghDristi temperature in the mountains, but rain is produced everywhere it has a climatology
    high = m.static[:, 0] >= 1000
    assert np.isnan(q[:, high]).all()
    r = m.predict("rain", 3, pd.Timestamp("2026-05-20"), ecmwf)
    assert np.isfinite(r[:, high]).mean() > 0.9


def test_output_directory_is_a_valid_data_stage(tmp_path):
    d = pipeline.out_dir()
    assert d.exists() and d.name == "forecast" and d.parent.name == "interim"


def test_live_fetch_retries_a_network_timeout(monkeypatch):
    import httpx

    calls = []

    class Ok:
        status_code = 200
        headers: dict = {}

        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": 1}

    def fake_get(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("handshake timed out")
        return Ok()

    monkeypatch.setattr(live.httpx, "get", fake_get)
    monkeypatch.setattr(live.time, "sleep", lambda s: None)
    assert live._get({}, 0.0) == [{"ok": 1}]
    assert len(calls) == 2


def test_today_is_published_as_raw_ecmwf_only():
    n, days = 6, 8
    dates = pd.date_range("2026-12-21", periods=days)
    raw = {v: np.tile(np.arange(days, dtype=float), (n, 1)) for v in live.VARIABLES}

    class FakeModels:
        lat, lon = np.full(n, 28.6), np.full(n, 77.2)
        amount = dict.fromkeys(pipeline.LEADS)

        def predict_rain_amount(self, lead, valid, today):
            return today["rain"] + 2

        def climatology(self, var, date):
            return np.full(n, 20.0)

        def predict(self, var, lead, valid, today):
            return np.stack([today[var] - 1, today[var], today[var] + 1])

    grids = pipeline.build_grids(dates, raw, FakeModels())
    assert {p for (_, lead, p) in grids if lead == pipeline.TODAY} == {"ecmwf_raw"}
    assert {(v, p) for (v, lead, p) in grids if lead == 3 and p.startswith("risk_")} == set(risk.HAZARDS.values())
    assert {lead for (_, lead, _) in grids} == {0, *pipeline.LEADS}
    assert (grids[("tmax", 0, "ecmwf_raw")] == 0).all()
    assert (grids[("tmax", 3, "ml_p50")] == 3).all()
    assert (grids[("rain", 3, "ml_mean")] == 5).all()
    assert [v for (v, lead, p) in grids if lead == 3 and p == "ml_mean"] == ["rain"]
    pipeline.check_grids(grids, n)
