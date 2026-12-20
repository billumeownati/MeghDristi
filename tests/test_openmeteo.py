import numpy as np
import pandas as pd
import pytest

from meghdristi.data.locations import farthest_point_sample
from meghdristi.data.openmeteo import HOURLY, LEADS, hourly_to_daily


def _payload(hours: int = 48, hole: int | None = None) -> dict:
    t = pd.date_range("2025-08-01", periods=hours, freq="h")
    hourly: dict[str, list] = {"time": [x.strftime("%Y-%m-%dT%H:%M") for x in t]}
    for var in HOURLY:
        for lead in LEADS:
            key = var if lead == 0 else f"{var}_previous_day{lead}"
            values = [float(i % 24) for i in range(hours)]  # 0..23 each day
            if hole is not None and lead == 3 and var == "temperature_2m":
                values[hole] = np.nan
            hourly[key] = values
    return hourly


def test_daily_aggregation_values():
    df = hourly_to_daily(_payload())
    d = df[(df.lead == 1) & (df.date == "2025-08-01")].iloc[0]
    assert d.tmax == 23 and d.tmin == 0
    assert d.rain == sum(range(24))
    assert d.rh == pytest.approx(11.5)
    assert len(df) == len(LEADS) * 2


def test_incomplete_day_is_nan_only_for_affected_lead():
    df = hourly_to_daily(_payload(hole=5))
    bad = df[(df.lead == 3) & (df.date == "2025-08-01")].iloc[0]
    ok = df[(df.lead == 3) & (df.date == "2025-08-02")].iloc[0]
    other = df[(df.lead == 2) & (df.date == "2025-08-01")].iloc[0]
    assert np.isnan(bad.tmax) and np.isnan(bad.tmin)
    assert bad.rain == sum(range(24))  # rain series was complete
    assert ok.tmax == 23 and other.tmax == 23


def test_farthest_point_sample_is_spread_and_deterministic():
    lat, lon = np.meshgrid(np.arange(10.0, 20.0, 0.25), np.arange(70.0, 80.0, 0.25), indexing="ij")
    cells = np.column_stack([lat.ravel(), lon.ravel()])
    a = farthest_point_sample(cells, 25)
    b = farthest_point_sample(cells, 25)
    assert (a == b).all() and len(set(a)) == 25
    picked = cells[a]
    # 25 points on a 10x10 degree box should be at least ~1.5 degrees apart.
    d = np.hypot(*(picked[:, None, :] - picked[None, :, :]).transpose(2, 0, 1))
    np.fill_diagonal(d, np.inf)
    assert d.min() > 1.5


def test_farthest_point_sample_n_larger_than_cells_returns_all():
    cells = np.array([[10.0, 70.0], [11.0, 71.0]])
    assert farthest_point_sample(cells, 5).tolist() == [0, 1]


def test_prefix_of_sample_is_itself_spread_out():
    lat, lon = np.meshgrid(np.arange(10.0, 20.0, 0.25), np.arange(70.0, 80.0, 0.25), indexing="ij")
    cells = np.column_stack([lat.ravel(), lon.ravel()])
    first = cells[farthest_point_sample(cells, 40)][:10]
    d = np.hypot(*(first[:, None, :] - first[None, :, :]).transpose(2, 0, 1))
    np.fill_diagonal(d, np.inf)
    assert d.min() > 2.5  # 10 points over a 10x10 degree box, still far apart


def test_empty_month_is_rejected_not_cached(tmp_path, monkeypatch):
    from meghdristi.data import openmeteo

    monkeypatch.setenv("MEGHDRISTI_ROOT", str(tmp_path))
    nan_rows = pd.DataFrame({"loc_id": [0], "date": ["2024-01-01"], "lead": [1],
                             "tmax": [np.nan], "rain": [np.nan], "mslp": [np.nan]})
    monkeypatch.setattr(openmeteo, "_fetch_locations", lambda *a, **k: nan_rows)
    locs = pd.DataFrame({"loc_id": [0], "lat": [10.0], "lon": [70.0]})
    with pytest.raises(openmeteo.EmptyMonth):
        openmeteo.fetch_month(locs, 2024, 1)
    assert not list(tmp_path.rglob("*.parquet"))
