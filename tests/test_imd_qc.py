import numpy as np
import pandas as pd
import pytest

from meghdristi.data import imd_qc as q
from meghdristi.stats.homogeneity import pettitt, sen_slope, snht


def test_longest_run_counts_identical_consecutive_values_per_cell():
    a = np.array([[1, 5], [1, 6], [1, 6], [2, 6], [3, 7]], dtype=float)  # (time=5, cells=2)
    assert q.longest_run(a).tolist() == [3, 3]
    nan = np.array([[1.0], [np.nan], [np.nan], [np.nan]])
    assert q.longest_run(nan).tolist() == [1]  # runs of NaN never count


def test_longest_run_positive_only_ignores_dry_days():
    a = np.array([[0.0], [0.0], [0.0], [0.0], [2.0], [2.0], [2.0]])
    assert q.longest_run(a).tolist() == [4]
    assert q.longest_run(a, positive_only=True).tolist() == [3]


def test_pettitt_and_snht_find_an_injected_step():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 1, 70)
    x[40:] += 3.0
    for test in (pettitt, snht):
        b = test(x)
        assert b is not None and b.p < 0.001
        assert abs(b.index - 39) <= 2
        assert b.shift == pytest.approx(3.0, abs=1.0)


def test_homogeneity_tests_do_not_fire_on_noise_and_skip_short_series():
    rng = np.random.default_rng(2)
    assert pettitt(rng.normal(size=70)).p > 0.05
    assert snht(rng.normal(size=70)).p > 0.05
    assert pettitt(np.arange(10.0)) is None and snht(np.arange(10.0)) is None
    assert snht(np.ones(40)) is None  # constant series has no variance


def test_tests_skip_nan_years_and_report_index_in_original_positions():
    rng = np.random.default_rng(3)
    x = rng.normal(0, 1, 60)
    x[30:] += 4.0
    x[[3, 10, 11]] = np.nan
    b = pettitt(x)
    assert b.p < 0.001 and abs(b.index - 29) <= 2


def test_detrend_removes_a_steady_trend_so_it_is_not_reported_as_a_break():
    x = np.arange(60) * 0.05 + np.random.default_rng(4).normal(0, 0.05, 60)
    assert pettitt(x).p < 0.001  # the raw trend fires the test
    assert pettitt(q.detrend(x)).p > 0.05  # but not once detrended
    assert sen_slope(x) == pytest.approx(0.05, abs=0.01)


def test_area_anomaly_is_not_shifted_by_a_cell_that_stops_reporting():
    years, lat = 40, np.array([10.0, 12.0])
    base = np.linspace(0, 1, years)  # same pattern in both cells
    s = np.stack([base + 20.0, base + 30.0], axis=1)[:, :, None]  # (years, lat, lon=1), very different levels
    full = q.area_anomaly(s, lat)
    s2 = s.copy()
    s2[25:, 1, 0] = np.nan  # the warm cell drops out for the last 15 years
    dropped = q.area_anomaly(s2, lat)
    assert np.nanmax(np.abs(full - dropped)) < 0.35  # level difference of 10 C does not leak into the mean
    assert q.constant_network_anomaly(s2, lat).shape == (years,)


def test_network_changes_lists_only_large_jumps():
    rows = pd.DataFrame(
        {
            "var": ["tmax"] * 5,
            "year": [2000, 2001, 2002, 2003, 2004],
            "cells_reporting": [100, 101, 110, 110, 105],
        }
    )
    c = q.network_changes(rows)
    assert c["year"].tolist() == [2002, 2004] and c["change"].tolist() == [9, -5]


def test_zero_filled_cells_counts_years_and_flags_always_zero():
    years = [2000, 2001, 2002, 2003, 2004, 2005, 2006, 2007, 2008, 2009]
    annual = np.full((10, 2, 2), 800.0)
    annual[:, 0, 0] = 0.0  # zero every year: no data at all
    annual[3, 0, 1] = 0.0  # one zero year
    annual[:, 1, 1] = np.nan  # outside the mask: NaN is not a zero
    lat = np.array([10.0, 10.25])
    lon = np.array([70.0, 70.25])
    cells = q.zero_filled_cells(annual, lat, lon, years)
    assert len(cells) == 2
    top = cells.iloc[0]
    assert (top.lat, top.lon, top.zero_years, bool(top.always_zero)) == (10.0, 70.0, 10, True)
    one = cells.iloc[1]
    got = (one.lon, one.zero_years, one.first_year, one.last_year, bool(one.always_zero))
    assert got == (70.25, 1, 2003, 2003, False)
    assert q.zero_filled_years(annual).sum(axis=(1, 2)).tolist() == [1, 1, 1, 2, 1, 1, 1, 1, 1, 1]


def test_zero_filled_cells_empty_when_every_year_has_rain():
    annual = np.full((5, 2, 2), 500.0)
    out = q.zero_filled_cells(annual, np.array([1.0, 2.0]), np.array([3.0, 4.0]), [1, 2, 3, 4, 5])
    assert out.empty and "always_zero" in out.columns
