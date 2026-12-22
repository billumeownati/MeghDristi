"""Downscaling: interpolation, block folds, quantile mapping and the Earth Engine pixel placement."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("scipy")  # the stats extra; CI installs the base package only

from meghdristi.data import gee_downscale as G  # noqa: E402
from meghdristi.models import downscale as D  # noqa: E402


def test_bilinear_reproduces_a_plane_and_refuses_points_outside():
    lat, lon = np.meshgrid(G.FINE.lat, G.FINE.lon, indexing="ij")
    index, weight = D.bilinear(G.COARSE, lat.ravel(), lon.ravel())
    clat, clon = np.meshgrid(G.COARSE.lat, G.COARSE.lon, indexing="ij")
    plane = (2 * clat - 3 * clon).ravel()
    assert (plane[index] * weight).sum(axis=1) == pytest.approx((2 * lat - 3 * lon).ravel(), abs=1e-3)
    with pytest.raises(ValueError, match="outside"):
        D.bilinear(G.COARSE, np.array([40.0]), np.array([90.0]))


def test_folds_keep_whole_blocks_together():
    lat, lon = np.array([22.1, 23.9, 22.1, 24.1]), np.array([86.1, 87.9, 88.1, 86.1])
    fold = D.blocks_to_folds(lat, lon)
    assert fold[0] == fold[1]  # same 2 degree square
    assert fold[0] != fold[2] and fold[0] != fold[3]  # its neighbours are held out separately


def test_quantile_mapping_recovers_a_scaled_distribution():
    rng = np.random.default_rng(0)
    model = np.where(rng.random(5000) < 0.5, 0.0, rng.gamma(1.0, 5.0, 5000))
    obs = model * 2
    x = np.array([0.0, 1.0, 10.0])
    assert D.quantile_map(model, obs, x) == pytest.approx(2 * x, rel=0.03, abs=0.05)
    beyond = np.array([model.max() + 10])  # past the training range the last difference is kept
    assert D.quantile_map(model, obs, beyond) == pytest.approx(beyond + model.max())
