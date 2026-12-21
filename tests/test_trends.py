"""RQ1 trend analysis: FDR control, indices on hand-built rainfall, trend recovery, return-level ratio."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from meghdristi.stats import trends as T


def test_benjamini_hochberg_known_case_and_nan_handling():
    p = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, np.nan])
    # m = 8 finite values, alpha 0.1, thresholds k/8 * 0.1: 0.0125, 0.025, 0.0375, 0.05, 0.0625, 0.075, 0.0875, 0.1.
    # The largest k with p_(k) <= threshold is 7 (0.074 <= 0.0875), so the seven smallest are rejected, 0.205 is not.
    rej = T.benjamini_hochberg(p, 0.1)
    assert rej.tolist() == [True] * 7 + [False, False]
    assert not T.benjamini_hochberg(np.array([0.5, 0.6, 0.7]), 0.1).any()
    assert not T.benjamini_hochberg(np.array([np.nan, np.nan]), 0.1).any()


def test_fdr_is_stricter_than_uncorrected_tests_on_pure_noise():
    rng = np.random.default_rng(0)
    p = rng.uniform(size=5000)  # no real effects
    assert (p < 0.05).mean() == pytest.approx(0.05, abs=0.01)
    assert T.benjamini_hochberg(p, 0.1).sum() < 5  # almost nothing survives


def _synthetic_rain(years=(1990, 1993)):
    dates = pd.date_range(f"{years[0]}-01-01", f"{years[1]}-12-31")
    rain = np.zeros((len(dates), 2), dtype=np.float32)
    rain[:, 1] = 2.0  # cell 1: a steady 2 mm every day
    # cell 0: a few known heavy days in 1991 and 1992
    for d, v in (("1991-07-10", 120.0), ("1991-07-11", 160.0), ("1992-08-01", 90.0), ("1990-07-01", 5.0)):
        rain[dates.get_loc(pd.Timestamp(d)), 0] = v
    return rain, dates


def test_annual_indices_count_what_they_should():
    rain, dates = _synthetic_rain()
    ann = T.annual_rain_indices(rain, dates)
    iy = {int(y): i for i, y in enumerate(ann.years)}
    assert ann.idx["rx1day"][iy[1991], 0] == pytest.approx(160.0)
    assert ann.idx["r1mm"][iy[1991], 0] == 2 and ann.idx["r1mm"][iy[1993], 0] == 0
    assert ann.idx["prcptot"][iy[1991], 0] == pytest.approx(280.0)
    assert ann.ge100[iy[1991], 0] == 2 and ann.ge150[iy[1991], 0] == 1 and ann.ge150[iy[1992], 0] == 0
    assert ann.idx["sdii"][iy[1991], 0] == pytest.approx(140.0) and np.isnan(ann.idx["sdii"][iy[1993], 0])
    assert ann.idx["prcptot"][iy[1991], 1] == pytest.approx(2.0 * 365)
    assert ann.idx["jjas_total"][iy[1991], 1] == pytest.approx(2.0 * 122)  # Jun-Sep = 122 days


def test_cell_years_with_too_few_valid_days_are_nan_not_zero():
    rain, dates = _synthetic_rain()
    rain[dates.year == 1992, 1] = np.nan  # a whole missing year for cell 1
    rain[(dates.year == 1991) & (dates.dayofyear > 100), 1] = np.nan  # most of a year missing
    ann = T.annual_rain_indices(rain, dates)
    iy = {int(y): i for i, y in enumerate(ann.years)}
    assert np.isnan(ann.idx["prcptot"][iy[1992], 1]) and np.isnan(ann.idx["prcptot"][iy[1991], 1])
    assert np.isfinite(ann.idx["prcptot"][iy[1990], 1])


def test_region_mask_is_inclusive_box():
    lat, lon = np.array([20.0, 28.0, 30.0]), np.array([80.0, 74.5, 80.0])
    assert T.region_mask(lat, lon, T.REGIONS["Central India"]).tolist() == [True, True, False]


def test_trend_series_recovers_a_known_slope_and_a_flat_series():
    pytest.importorskip("pymannkendall")
    rng = np.random.default_rng(3)
    years = np.arange(1951, 2026)
    x = 100 + 0.5 * (years - 1951) + rng.normal(0, 3, len(years))  # +5 per decade
    t = T.trend_series(x, years)
    assert t["slope_decade"] == pytest.approx(5.0, abs=0.7) and t["p"] < 0.001 and t["z"] > 0
    flat = T.trend_series(rng.normal(0, 1, len(years)), years)
    assert flat["p"] > 0.01
    assert np.isnan(T.trend_series(np.full(len(years), 3.0), years)["p"])  # constant series: no test
    short = T.trend_series(x[:20], years[:20])
    assert np.isnan(short["p"]) and short["n"] == 20


def test_sen_slope_uses_real_years_when_values_are_missing():
    pytest.importorskip("pymannkendall")
    years = np.arange(1951, 2026)
    x = 2.0 * (years - 1951).astype(float)  # 20 per decade exactly
    x[10:20] = np.nan
    assert T.trend_series(x, years)["slope_decade"] == pytest.approx(20.0)


def test_return_level_ratio_detects_a_change_and_not_stability():
    pytest.importorskip("scipy")
    rng = np.random.default_rng(1)
    years = np.arange(1951, 2026)
    n_cells = 20
    base = rng.gumbel(50, 12, size=(len(years), n_cells)) * np.exp(rng.normal(0, 0.1, n_cells))[None, :]
    mask = np.ones(n_cells, bool)
    same = T.return_level_change(base, years, mask, n_boot=40, max_cells=20)
    assert same["lo"] < 1.0 < same["hi"]
    bigger = base.copy()
    bigger[years >= 1991] *= 1.3
    up = T.return_level_change(bigger, years, mask, n_boot=40, max_cells=20)
    assert up["ratio"] == pytest.approx(1.3, abs=0.12) and up["lo"] > 1.0
