import numpy as np
import pytest

from meghdristi.stats import climate
from meghdristi.stats import trends as T


def test_grid_index_finds_cells_on_a_north_to_south_grid():
    grid_lat = np.array([38.5, 38.25, 38.0, 37.75])
    grid_lon = np.array([66.5, 66.75, 67.0])
    iy, ix = climate.grid_index(np.array([37.75, 38.5]), np.array([67.0, 66.5]), grid_lat, grid_lon)
    assert iy.tolist() == [3, 0]
    assert ix.tolist() == [2, 0]


def test_grid_index_refuses_cells_between_grid_points():
    grid_lat = np.array([38.5, 38.25, 38.0])
    grid_lon = np.array([66.5, 66.75, 67.0])
    with pytest.raises(ValueError):
        climate.grid_index(np.array([38.3]), np.array([66.75]), grid_lat, grid_lon)


def test_area_series_averages_only_the_masked_cells():
    values = np.array([[1.0, 3.0, 100.0], [2.0, np.nan, 100.0]])
    assert climate.area_series(values, np.array([True, True, False])).tolist() == [2.0, 2.0]


def test_region_masks_keep_to_low_ground():
    lat = np.array([25.0, 25.0])
    lon = np.array([80.0, 81.0])
    masks = climate.region_masks(lat, lon, np.array([True, False]))
    assert masks["All India"].tolist() == [True, False]
    assert masks["Central India"].tolist() == [True, False]


def test_rain_check_compares_before_and_after_the_step_and_year_to_year_changes():
    pytest.importorskip("pymannkendall")
    years = np.arange(1951, 2026)
    wiggle = np.tile([0.0, 2.0, 1.0], 25)
    step = np.where(years >= climate.STEP_YEAR, 10.0, 0.0)
    imd = (20 + step + wiggle)[:, None]
    flat = (20 + wiggle)[:, None]  # the same ups and downs without the step
    era = climate.Yearly(years, {band: flat for band in climate.RAIN_THRESHOLDS.values()})
    masks = {"box": np.array([True])}
    out = climate.rain_check(era, {mm: imd for mm in climate.RAIN_THRESHOLDS}, masks)
    one = out[out["mm"] == 100.0].set_index("source")
    assert one.loc["IMD", "after"] - one.loc["IMD", "before"] == pytest.approx(10.0, abs=0.1)
    assert one.loc["ERA5-Land", "ratio"] == pytest.approx(1.0, abs=0.01)
    assert one.loc["IMD", "r_change"] > 0.7  # one step among 74 changes barely disturbs it


def test_layer_leaves_cells_outside_the_mask_empty():
    pytest.importorskip("pymannkendall")
    years = np.arange(1951, 2026)
    rising = np.linspace(0, 7.4, len(years)) + np.tile([0.0, 0.3, 0.1], 25)
    values = np.stack([rising, rising], axis=1)
    out = climate.layer("x", "X", "mm", "note", values, years, np.array([True, False]), T.MIN_YEARS)
    assert out["slope"][1] is None
    assert out["slope"][0] == pytest.approx(1.0, abs=0.05)
    assert out["significant"] == "10"
    assert len(out["series"]) == len(years)
    assert out["from"] == 1951 and out["to"] == 2025


def test_layer_shows_a_count_that_never_happens_as_no_change():
    pytest.importorskip("pymannkendall")
    years = np.arange(1951, 2026)
    some = np.tile([0.0, 2.0, 1.0], 25)
    values = np.stack([np.zeros(len(years)), some, np.full(len(years), np.nan)], axis=1)
    out = climate.layer("x", "X", "days", "note", values, years, np.ones(3, dtype=bool), T.MIN_YEARS)
    assert out["slope"][0] == 0.0
    assert out["slope"][2] is None
    assert out["significant"][0] == "0"
