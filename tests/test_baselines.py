"""Leakage and correctness checks for the splits, metrics and baseline models (synthetic data, offline)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from meghdristi.evaluation import metrics as M
from meghdristi.evaluation import splits as S
from meghdristi.models import baselines as B
from meghdristi.models import nwp as N


def _dates(start="2000-01-01", end="2005-12-31"):
    return pd.date_range(start, end, freq="D")


def _series(dates, n_cells=6, seed=0):
    """Seasonal cycle + AR(1) noise per cell."""
    rng = np.random.default_rng(seed)
    t = np.arange(len(dates))
    seasonal = 25 + 8 * np.sin(2 * np.pi * t / 365.25)[:, None] + np.arange(n_cells)[None, :]
    noise = np.zeros((len(dates), n_cells))
    for i in range(1, len(dates)):
        noise[i] = 0.7 * noise[i - 1] + rng.normal(0, 1, n_cells)
    return (seasonal + noise).astype(np.float32)


# --- splits -------------------------------------------------------------------------------------------------------


def test_periods_are_consecutive_and_disjoint():
    S.check_periods()
    d = _dates("1981-01-01", "2025-12-31")
    masks = [S.period_mask(d, p) for p in (S.TRAIN, S.VAL, S.TEST)]
    assert (sum(m.astype(int) for m in masks) == 1).all()


def test_rolling_origin_trains_only_on_the_past_with_embargo():
    d = _dates("2024-02-01", "2025-07-31")
    for lead in (1, 7):
        seen = 0
        for month, train, test in S.rolling_origin_months(d, "2024-08", "2025-07", lead):
            seen += 1
            start = pd.Period(month).start_time
            assert d[train].max() < start - pd.Timedelta(days=lead + S.EMBARGO_DAYS)
            assert (d[test] >= start).all() and (d[test].to_period("M") == pd.Period(month)).all()
            assert not (train & test).any()
        assert seen == 12


# --- climatology and baselines -------------------------------------------------------------------------------------


def test_climatology_recovers_the_seasonal_cycle_and_ignores_missing_values():
    d = _dates()
    obs = _series(d)
    obs[100:200, 0] = np.nan
    clim = B.Climatology(3).fit(obs, d)
    pred = clim.predict(d)
    assert pred.shape == obs.shape
    assert np.nanmean(np.abs(pred - obs)) < 2.0
    assert np.isfinite(clim.sigma).all()


def test_climatology_depends_only_on_the_dates_it_is_given():
    """Training-period-only rule: changing values outside the training dates cannot change the fit."""
    d = _dates()
    obs = _series(d)
    train = S.period_mask(d, ("2000-01-01", "2003-12-31"))
    a = B.Climatology(3).fit(obs[train], d[train])
    obs2 = obs.copy()
    obs2[~train] += 100.0
    b = B.Climatology(3).fit(obs2[train], d[train])
    np.testing.assert_array_equal(a.beta, b.beta)


def test_persistence_reads_exactly_lead_plus_obs_lag_days_back():
    d = _dates()
    obs = _series(d)
    idx = np.arange(1000, 1100)
    for lead in (1, 4, 7):
        pred = B.persistence(obs, idx, lead)
        np.testing.assert_array_equal(pred, obs[idx - (lead + S.OBS_LAG)])


def test_baselines_never_read_observations_after_the_issue_day():
    """Corrupt every observation from the issue day onward: persistence and ridge inputs must not change."""
    d = _dates()
    obs = _series(d)
    clim = B.Climatology(3).fit(obs, d)
    clim_all = clim.predict(d)
    idx = np.array([1500])
    lead = 3
    issue_day = 1500 - lead  # forecast issued on this day; newest usable observation is the day before
    base_persist = B.persistence(obs, idx, lead)

    def features(o):
        z = ((o - clim_all) / clim.sigma).astype(np.float32)
        return B.ridge_features(z, B.rolling_mean_7(z), idx, d, lead)

    base_feat = features(obs)
    corrupted = obs.copy()
    corrupted[issue_day:] = 1e6
    np.testing.assert_array_equal(B.persistence(corrupted, idx, lead), base_persist)
    np.testing.assert_array_equal(features(corrupted), base_feat)


def test_damped_persistence_damping_is_between_zero_and_one_and_shrinks_with_lead():
    d = _dates()
    obs = _series(d)
    clim = B.Climatology(3).fit(obs, d)
    anom = (obs - clim.predict(d)).astype(np.float32)
    train = np.arange(30, len(d))
    phi1 = B.fit_damping(anom, train, 1)
    phi7 = B.fit_damping(anom, train, 7)
    assert ((phi1 >= 0) & (phi1 <= 1)).all()
    assert (phi1 > phi7).all()  # AR(1) noise: the memory fades with lead


def test_ridge_beats_climatology_on_autocorrelated_noise_at_short_lead():
    d = _dates("1990-01-01", "2005-12-31")
    obs = _series(d, n_cells=20, seed=3)
    train = np.flatnonzero(d.year <= 2001)
    val = np.flatnonzero((d.year >= 2002) & (d.year <= 2003))
    test = np.flatnonzero(d.year >= 2004)
    clim = B.Climatology(3).fit(obs[train], d[train])
    clim_all = clim.predict(d)
    z = ((obs - clim_all) / clim.sigma).astype(np.float32)
    z7 = B.rolling_mean_7(z)
    model = B.RidgeAnomalyModel(lead=1).fit(z, z7, d, train, val)
    pred = model.predict(z, z7, clim.sigma, clim_all, d, test, non_negative=False)
    mse_ridge = np.nanmean((pred - obs[test]) ** 2)
    mse_clim = np.nanmean((clim_all[test] - obs[test]) ** 2)
    assert mse_ridge < 0.8 * mse_clim


def test_rolling_mean_7_needs_four_valid_days():
    x = np.arange(20, dtype=np.float32)[:, None].copy()
    m = B.rolling_mean_7(x)
    assert m[10, 0] == pytest.approx(np.mean(x[4:11, 0]))
    x[5:12, 0] = np.nan
    assert np.isnan(B.rolling_mean_7(x)[11, 0])


# --- metrics -------------------------------------------------------------------------------------------------------


def test_metrics_match_direct_computation():
    rng = np.random.default_rng(1)
    obs = rng.normal(size=(60, 30))
    clim = np.zeros_like(obs)
    pred = obs + rng.normal(0, 0.5, size=obs.shape) + 0.3
    s = M.day_stats(pred, obs, clim)
    assert M.rmse(s) == pytest.approx(np.sqrt(np.mean((pred - obs) ** 2)))
    assert M.mae(s) == pytest.approx(np.mean(np.abs(pred - obs)))
    assert M.bias(s) == pytest.approx(np.mean(pred - obs))
    assert M.acc(s) == pytest.approx(np.sum(pred * obs) / np.sqrt(np.sum(pred**2) * np.sum(obs**2)))
    ref = M.day_stats(clim, obs, clim)
    assert M.msess(ref, ref) == pytest.approx(0.0)
    assert M.msess(s, ref) == pytest.approx(1 - np.mean((pred - obs) ** 2) / np.mean(obs**2))


def test_missing_pairs_are_ignored():
    obs = np.ones((40, 5))
    pred = np.full((40, 5), 2.0)
    pred[:, 0] = np.nan
    s = M.day_stats(pred, obs, np.zeros_like(obs))
    assert s.n.sum() == 40 * 4
    assert M.rmse(s) == pytest.approx(1.0)


def test_bootstrap_interval_brackets_the_estimate():
    rng = np.random.default_rng(2)
    obs = rng.normal(size=(300, 10))
    pred = obs + rng.normal(0, 1, size=obs.shape)
    s = M.day_stats(pred, obs, np.zeros_like(obs))
    est, lo, hi = M.bootstrap_ci(M.rmse, s, n_boot=200)
    assert lo < est < hi
    assert hi - lo < 0.2


def test_diebold_mariano_detects_a_better_forecast_and_not_a_tie():
    pytest.importorskip("scipy")
    rng = np.random.default_rng(3)
    a = rng.gamma(2.0, 1.0, 400)
    stat, p = M.diebold_mariano(a * 0.7, a, horizon=3)
    assert stat < 0 and p < 0.01
    noise = rng.normal(0, 0.1, 400)
    _, p_tie = M.diebold_mariano(a + noise, a - noise, horizon=1)
    assert p_tie > 0.05


def test_categorical_scores():
    obs = np.array([[5.0, 0.0, 20.0, 0.0]])
    pred = np.array([[6.0, 3.0, 0.0, 0.0]])
    c = M.categorical_stats(pred, obs, 2.5)
    assert (c.hits[0], c.misses[0], c.false_alarms[0]) == (1, 1, 1)
    assert M.csi(c) == pytest.approx(1 / 3)
    assert M.frequency_bias(c) == pytest.approx(1.0)


# --- post-processing ------------------------------------------------------------------------------------------------


def test_bias_corrected_forecast_removes_a_constant_offset_using_only_earlier_months():
    d = _dates("2024-02-01", "2025-07-31")
    rng = np.random.default_rng(4)
    obs = 20 + rng.normal(0, 1, (len(d), 5))
    nwp = obs + 3.0
    nwp[d >= "2025-01-01"] += 5.0  # a later shift the correction cannot know about before it happens
    pred = N.bias_corrected(d, obs, nwp, lead=1, first_test_month="2024-08", last_test_month="2025-07",
                            non_negative=False)  # fmt: skip
    aug = (d >= "2024-08-01") & (d <= "2024-08-31")
    assert np.nanmean(pred[aug] - obs[aug]) == pytest.approx(0.0, abs=1e-5)
    jan = (d >= "2025-01-01") & (d <= "2025-01-31")
    assert np.nanmean(pred[jan] - obs[jan]) > 4.0  # the jump is not anticipated: no look-ahead
    assert np.isnan(pred[d < "2024-08-01"]).all()
