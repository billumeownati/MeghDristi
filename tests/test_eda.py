"""Statistics behind the IMD EDA, on synthetic data with known answers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from meghdristi.stats import eda


def test_doy_index_folds_leap_day():
    t = pd.DatetimeIndex(["2023-01-01", "2023-12-31", "2024-02-28", "2024-02-29", "2024-03-01", "2024-12-31"])
    assert eda.doy_index(t).tolist() == [0, 364, 58, 58, 59, 364]


def test_daily_climatology_recovers_a_seasonal_cycle():
    t = pd.date_range("2001-01-01", "2010-12-31")
    idx = eda.doy_index(t)
    cycle = 20 + 8 * np.sin(2 * np.pi * idx / 365)
    x = np.column_stack([cycle, cycle + 3]) + np.random.default_rng(0).normal(0, 0.5, (len(t), 2))
    clim = eda.daily_climatology(x, idx, harmonics=2)
    assert clim.shape == (365, 2)
    expected = 20 + 8 * np.sin(2 * np.pi * np.arange(365) / 365)
    assert np.abs(clim[:, 0] - expected).max() < 0.5
    assert np.allclose(clim[:, 1] - clim[:, 0], 3, atol=0.3)


def test_daily_climatology_leaves_cells_with_gaps_nan_and_floors_rain():
    t = pd.date_range("2001-01-01", "2003-12-31")
    idx = eda.doy_index(t)
    x = np.zeros((len(t), 2))
    x[idx == 10, 1] = np.nan  # day 11 is never observed for the second cell
    clim = eda.daily_climatology(x, idx, floor_zero=True)
    assert np.isfinite(clim[:, 0]).all() and np.isnan(clim[:, 1]).all()
    assert (clim[:, 0] >= 0).all()


def test_gamma_shape_scale_recovers_parameters():
    rng = np.random.default_rng(1)
    wet = np.column_stack([rng.gamma(0.8, 12.0, 20000), rng.gamma(2.0, 5.0, 20000)])
    shape, scale = eda.gamma_shape_scale(wet)
    assert shape == pytest.approx([0.8, 2.0], rel=0.05)
    assert scale == pytest.approx([12.0, 5.0], rel=0.05)


def test_rain_statistics_counts_wet_days_and_totals():
    pytest.importorskip("scipy")
    t = pd.date_range("2000-01-01", "2001-12-31")
    x = np.zeros((len(t), 1))
    x[:: 10, 0] = 10.0  # one wet day in ten, 10 mm each
    out = eda.rain_statistics(x, t)
    assert out.wet_day_freq.iloc[0] == pytest.approx(0.1, abs=0.005)
    assert out.sdii_mm.iloc[0] == pytest.approx(10.0)
    assert out.rain_annual_mm.iloc[0] == pytest.approx(x.sum() / 2)


def test_lagged_acf_of_an_ar1_series():
    rng = np.random.default_rng(2)
    n, phi = 30000, 0.7
    e = rng.normal(size=n)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    acf = eda.lagged_acf(x[:, None], 3)
    assert acf[:, 0] == pytest.approx([phi, phi**2, phi**3], abs=0.03)


def test_lagged_acf_ignores_pairs_outside_the_season():
    x = np.tile([1.0, -1.0], 500)[:, None]  # perfect lag-1 anti-correlation
    season = np.ones(1000, dtype=bool)
    assert eda.lagged_acf(x, 1, season)[0, 0] == pytest.approx(-1.0, abs=0.01)
    season[::2] = False  # every pair now has one day outside the season
    assert np.isnan(eda.lagged_acf(x, 1, season)[0, 0]) or eda.lagged_acf(x, 1, season)[0, 0] == 0


def test_haversine_one_degree_of_latitude():
    assert eda.haversine_km(10.0, 70.0, 11.0, 70.0) == pytest.approx(111.2, abs=0.3)


def test_correlation_by_distance_and_efolding():
    rng = np.random.default_rng(3)
    lon = np.arange(0, 20, 1.0)
    lat = np.zeros_like(lon)
    km = eda.haversine_km(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    cov = np.exp(-km / 400.0)  # true e-folding distance 400 km
    x = rng.multivariate_normal(np.zeros(lon.size), cov, size=4000)
    curve = eda.correlation_by_distance(x, lat, lon, bin_km=100, max_km=1500)
    assert curve["corr"].is_monotonic_decreasing or curve["corr"].iloc[0] > curve["corr"].iloc[-1]
    assert eda.efolding_km(curve) == pytest.approx(400, abs=80)


def test_efolding_is_nan_when_correlation_never_decays():
    curve = pd.DataFrame({"corr": [0.9, 0.8, 0.7]}, index=pd.Index([50.0, 150.0, 250.0], name="distance_km"))
    assert np.isnan(eda.efolding_km(curve))


def test_eof_finds_the_planted_pattern_and_fixes_its_sign():
    rng = np.random.default_rng(4)
    lat = np.array([10.0, 10.0, 20.0, 20.0, 30.0])
    pattern = np.array([1.0, 1.0, -1.0, -1.0, 0.0])
    pc = rng.normal(size=400)
    data = np.outer(pc, pattern) + rng.normal(0, 0.05, (400, 5))
    out = eda.eof(data, lat, 2)
    assert out["explained"][0] > 0.95
    p = out["patterns"][0] / np.abs(out["patterns"][0]).max()
    assert abs(np.corrcoef(p, pattern)[0, 1]) > 0.99
    assert p[np.argmax(np.abs(p))] > 0  # largest-magnitude loading positive


def test_pentad_anomalies_have_zero_mean_per_pentad():
    t = pd.date_range("2000-01-01", "2004-12-31")
    x = np.random.default_rng(5).gamma(1.0, 5.0, (len(t), 3))
    anom, years = eda.pentad_anomalies(x, t)
    assert anom.shape == (5 * 24, 3) and years.tolist() == [2000, 2001, 2002, 2003, 2004]
    assert np.allclose(anom.reshape(5, 24, 3).mean(axis=0), 0, atol=1e-9)


def test_window_total():
    t = pd.date_range("2020-01-01", periods=10)
    x = np.ones((10, 2))
    assert eda.window_total(x, t, "2020-01-03", "2020-01-05").tolist() == [3.0, 3.0]
