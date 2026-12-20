import zipfile

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from meghdristi.data import era5
from meghdristi.data.era5 import GROUPS, area_for, available_months, build_request, expected_days


def test_area_is_north_west_south_east():
    n, w, s, e = area_for("india")
    assert n > s and e > w
    assert (n, w, s, e) == (38.75, 66.0, 6.0, 100.5)


def test_request_fields():
    req = build_request(GROUPS["max"], 2024, [1, 2])
    assert req["daily_statistic"] == "daily_maximum"
    assert req["time_zone"] == "utc+05:30"
    assert req["month"] == ["01", "02"] and req["year"] == "2024"
    assert req["product_type"] == "reanalysis"
    assert "2m_temperature" in req["variable"]


def test_land_request_has_no_product_type_and_uses_deep_dive_box():
    req = build_request(GROUPS["land_max"], 2020, [6])
    assert "product_type" not in req
    n, w, s, e = req["area"]
    assert (w, s, e, n) == (85.8, 21.5, 97.5, 29.5)


def test_available_months_respects_lag():
    today = pd.Timestamp("2026-12-20")
    assert available_months(2025, today) == list(range(1, 13))
    assert available_months(2026, today) == list(range(1, 12))  # Nov ends 30 Nov, Dec not finished
    assert available_months(2027, today) == []
    # a month is withheld until LAG_DAYS after it ends
    assert available_months(2026, pd.Timestamp("2026-12-05")) == list(range(1, 11))


def test_expected_days_handles_leap_year():
    assert expected_days(2024, list(range(1, 13))) == 366
    assert expected_days(2025, [2]) == 28


def _nc(path, var, days=3, nan=False):
    t = pd.date_range("2024-01-01", periods=days)
    data = np.full((days, 2, 2), np.nan if nan else 1.0, dtype="float32")
    xr.Dataset(
        {var: (("valid_time", "latitude", "longitude"), data)},
        coords={"valid_time": t, "latitude": [10.0, 10.25], "longitude": [70.0, 70.25]},
    ).to_netcdf(path)


def test_zip_of_netcdfs_is_merged_into_one_file(tmp_path):
    _nc(tmp_path / "a.nc", "t2m")
    _nc(tmp_path / "b.nc", "tp")
    zpath = tmp_path / "download.nc"
    with zipfile.ZipFile(zpath, "w") as z:
        z.write(tmp_path / "a.nc", "a.nc")
        z.write(tmp_path / "b.nc", "b.nc")
    era5.normalize_download(zpath)
    assert not zipfile.is_zipfile(zpath)
    with xr.open_dataset(zpath) as ds:
        assert set(ds.data_vars) == {"t2m", "tp"}


def test_validate_rejects_wrong_day_count_missing_vars_and_all_nan(tmp_path):
    group = GROUPS["sum"]  # one variable
    ok = tmp_path / "ok.nc"
    _nc(ok, "tp", days=3)
    era5.validate(ok, group, 3)
    with pytest.raises(ValueError, match="days"):
        era5.validate(ok, group, 4)
    with pytest.raises(ValueError, match="variables"):
        era5.validate(ok, GROUPS["max"], 3)  # needs two variables
    bad = tmp_path / "nan.nc"
    _nc(bad, "tp", days=3, nan=True)
    with pytest.raises(ValueError, match="all NaN"):
        era5.validate(bad, group, 3)
