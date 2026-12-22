import numpy as np
import pandas as pd
import pytest

from meghdristi.data import imd_realtime as rt

pytest.importorskip("lightgbm")

from meghdristi.evaluation import verify  # noqa: E402


@pytest.fixture
def realtime_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "folder", lambda var: tmp_path)
    return tmp_path


def write_grid(var, day, fill, at=None):
    g = rt.GRIDS[var]
    a = np.full((g.nlat, g.nlon), fill, dtype="<f4")
    for (lat, lon), value in (at or {}).items():
        a[round((lat - g.lat0) / g.step), round((lon - g.lon0) / g.step)] = value
    a.tofile(rt.path_for(var, pd.Timestamp(day)))


def test_missing_values_and_missing_days_become_nan(realtime_dir):
    write_grid("rain", "2026-01-01", -999.0, {(20.0, 78.0): 12.5})
    days = pd.DatetimeIndex(["2026-01-01", "2026-01-02"])
    out = rt.at_points("rain", days, np.array([20.0, 25.0]), np.array([78.0, 80.0]))
    assert out[0, 0] == 12.5
    assert np.isnan(out[0, 1]) and np.isnan(out[1]).all()


def test_temperature_is_averaged_over_the_one_degree_box(realtime_dir):
    write_grid("tmax", "2026-01-01", 99.9, {(20.0, 78.0): 20.0, (20.5, 78.5): 22.0, (21.0, 79.0): 27.0})
    days = pd.DatetimeIndex(["2026-01-01"])
    out = verify.observed_realtime("tmax", days, np.array([20.25]), np.array([78.75]))  # box centre 20.5, 78.5
    assert out[0, 0] == pytest.approx(23.0)


def grids(ml, raw):
    return {("tmax", 1, "ml_p10"): ml - 1, ("tmax", 1, "ml_p50"): ml, ("tmax", 1, "ml_p90"): ml + 1,
            ("tmax", 1, "ecmwf_raw"): raw}  # fmt: skip


def test_score_day_scores_both_forecasts_on_the_same_cells():
    ml, raw = np.array([30.0, 31.0, 10.0]), np.array([33.0, 34.0, 10.0])
    obs, elev = np.array([30.5, 33.0, 0.0]), np.array([100.0, 100.0, 2000.0])  # the mountain cell is left out
    ours, ecmwf = verify.score_day("tmax", grids(ml, raw), 1, obs, elev)
    assert ours["n"] == ecmwf["n"] == 2
    assert ours["bias"] == pytest.approx(-1.25) and ecmwf["bias"] == pytest.approx(1.75)
    assert ours["coverage"] == 0.5 and ecmwf["coverage"] is None


def test_only_past_unscored_days_are_due():
    issue = {"date": pd.Timestamp("2026-12-20"), "model_version": "m", "grids": grids(np.zeros(1), np.zeros(1))}
    issue["grids"] |= {("tmax", 3, p): np.zeros(1) for p in ("ml_p10", "ml_p50", "ml_p90", "ecmwf_raw")}
    today = pd.Timestamp("2026-12-22")
    assert [(valid.day, lead) for valid, _, lead, _ in verify.due([issue], today, set())] == [(21, 1)]
    done = {(pd.Timestamp("2026-12-21").date(), "tmax", 1, "m")}
    assert verify.due([issue], today, done) == []


def test_forecasts_newer_than_the_observations_are_cut_off():
    from meghdristi.models.nwp import NwpData

    dates = pd.date_range("2025-12-30", "2026-01-02")
    nwp = NwpData(dates, np.array([0]), np.array([1.0]), {("rain", 1): np.arange(4.0)[:, None]})
    cut = nwp.upto(pd.Timestamp("2025-12-31"))
    assert list(cut.dates) == list(dates[:2])
    assert cut.values[("rain", 1)].ravel().tolist() == [0.0, 1.0]
