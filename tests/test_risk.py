"""IMD criteria, the risk levels read off the quantiles, and which places count as coastal."""

from __future__ import annotations

import numpy as np
import pytest

from meghdristi import risk


def test_heat_threshold_needs_both_the_floor_and_the_departure_until_45():
    clim = np.array([30.0, 38.0, 43.0, 30.0, 34.0])
    coastal = np.array([False, False, False, True, True])
    assert risk.thresholds("heat", clim, coastal) == pytest.approx([40.0, 42.5, 45.0, 37.0, 38.5])


def test_cold_threshold_on_plains_and_coast():
    clim = np.array([20.0, 12.0, 6.0, 18.0, 22.0])
    coastal = np.array([False, False, False, True, True])
    assert risk.thresholds("cold", clim, coastal) == pytest.approx([10.0, 7.5, 4.0, 13.5, 15.0])


def test_levels_count_how_many_quantiles_cross_the_threshold():
    clim, coastal = np.full(5, 30.0), np.zeros(5, dtype=bool)  # heat threshold 40
    q = np.array([[35, 36, 39, 41, np.nan], [37, 39, 41, 43, 41], [39, 41, 43, 45, 43]], dtype=float)
    out = risk.levels("heat", q, clim, coastal)
    assert out[:4].tolist() == [0, 1, 2, 3] and np.isnan(out[4])


def test_cold_levels_use_the_low_tail():
    clim, coastal = np.full(4, 16.0), np.zeros(4, dtype=bool)  # cold threshold 10
    q = np.array([[11, 9, 8, 6], [13, 11, 9, 8], [15, 13, 11, 9]], dtype=float)
    assert risk.levels("cold", q, clim, coastal).tolist() == [0, 1, 2, 3]


def test_coastal_mask_knows_the_coast_from_the_interior_and_from_land_borders():
    places = {  # lat, lon, coastal
        "Mumbai": (19.07, 72.88, True),
        "Chennai": (13.08, 80.27, True),
        "Port Blair": (11.62, 92.73, True),
        "Delhi": (28.61, 77.21, False),
        "Nagpur": (21.15, 79.09, False),
        "Amritsar": (31.63, 74.87, False),
        "Agartala": (23.83, 91.28, False),
    }
    lat, lon, want = (np.array(x) for x in zip(*places.values(), strict=True))
    assert dict(zip(places, risk.coastal_mask(lat, lon), strict=True)) == dict(zip(places, want, strict=True))
