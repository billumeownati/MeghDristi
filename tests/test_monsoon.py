import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")

from meghdristi.stats import monsoon as M  # noqa: E402


def test_jjas_totals_marks_short_seasons_missing():
    dates = pd.date_range("2000-01-01", "2000-12-31")
    rain = np.ones((len(dates), 2), dtype=np.float32)
    rain[(dates.month == 7) & (dates.day <= 10), 1] = np.nan
    years, totals = M.jjas_totals(rain, dates)
    assert years.tolist() == [2000]
    assert totals[0, 0] == 122
    assert np.isnan(totals[0, 1])


def test_partial_correlation_removes_the_shared_driver():
    rng = np.random.default_rng(1)
    z = rng.standard_normal(4000)
    x = z + 0.5 * rng.standard_normal(4000)
    y = z + 0.5 * rng.standard_normal(4000)
    assert M.corr(y, x) > 0.7
    assert abs(M.partial_corr(y, x, z)) < 0.05


def test_jjas_index_needs_all_four_months():
    months = pd.date_range("2000-01-01", "2001-08-01", freq="MS")
    series = pd.Series(months.month.astype(float), index=months)
    out = M.jjas_index(series, np.array([2000, 2001]))
    assert out[0] == 7.5
    assert np.isnan(out[1])


def test_detrend_removes_a_line():
    assert np.abs(M.detrend(3 + 2 * np.arange(20.0))).max() < 1e-9


def test_adjusted_rand_ignores_label_names():
    a = np.array([0, 0, 1, 1, 2, 2])
    assert M.adjusted_rand(a, np.array([5, 5, 3, 3, 4, 4])) == 1.0
    assert M.adjusted_rand(a, np.array([0, 1, 0, 1, 0, 1])) < 0.1


def test_kmeans_separates_two_groups_and_silhouette_is_high():
    rng = np.random.default_rng(2)
    x = np.vstack([rng.normal(0, 0.1, (50, 3)), rng.normal(5, 0.1, (50, 3))])
    labels = M.cluster(x, 2)
    assert len(set(labels[:50])) == 1 and labels[0] != labels[-1]
    assert M.silhouette(x, labels) > 0.9


def test_regions_are_numbered_north_to_south():
    assert M.order_by_latitude(np.array([0, 0, 1, 1]), np.array([10.0, 11.0, 30.0, 31.0])).tolist() == [1, 1, 0, 0]


def test_a_broken_relationship_is_more_variable_than_chance():
    rng = np.random.default_rng(3)
    x = rng.standard_normal(80)
    y = np.where(np.arange(80) < 40, x, -x) + 0.3 * rng.standard_normal(80)
    assert M.chance_of_swing(y, x, n_null=200)["p_std"] < 0.05
    change = M.period_change(y, x, np.arange(1950, 2030), split=1990, n_boot=200)
    assert change["early"] > 0.8 and change["late"] < -0.8
    assert change["diff_ci"][1] < 0
