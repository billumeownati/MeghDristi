"""Regridding and cube building, on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from meghdristi.data import cube, regrid


def _da(values, lat, lon, time=None):
    dims = ("lat", "lon") if time is None else ("time", "lat", "lon")
    coords = {"lat": lat, "lon": lon} if time is None else {"time": time, "lat": lat, "lon": lon}
    return xr.DataArray(np.asarray(values, dtype="float64"), dims=dims, coords=coords)


def test_imd_lattice_constants():
    lat, lon = regrid.imd_axes()
    assert (lat.size, lon.size) == (129, 135)
    assert lat[0] == 6.5 and lat[-1] == 38.5 and lon[0] == 66.5 and lon[-1] == 100.0


def test_subgrid_deep_dive_box():
    lat, lon = regrid.subgrid((85.8, 21.5, 97.5, 29.5))
    assert lat[0] == 21.5 and lat[-1] == 29.5 and lon[0] == 86.0 and lon[-1] == 97.5


def test_overlap_weights_cover_each_target_cell_fully():
    src = 0.1 * np.arange(10) + 0.05  # cells of 0.1 spanning 0.0 to 1.0
    dst = np.array([0.125, 0.375, 0.625, 0.875])
    w = regrid.overlap_weights(src, 0.1, dst, 0.25)
    assert w.shape == (4, 10)
    assert np.allclose(w.sum(axis=1), 1.0)


def test_conservative_preserves_constant_and_total():
    rng = np.random.default_rng(0)
    src_lat = 0.1 * np.arange(20) + 0.05
    src_lon = 0.1 * np.arange(30) + 0.05
    dst_lat = 0.25 * np.arange(8) + 0.125  # 0..2.0 exactly covers the source
    dst_lon = 0.25 * np.arange(12) + 0.125  # 0..3.0
    const = _da(np.full((20, 30), 7.0), src_lat, src_lon)
    out = regrid.conservative(const, "lat", "lon", 0.1, dst_lat, dst_lon)
    assert np.allclose(out.values, 7.0)
    field = _da(rng.normal(size=(20, 30)), src_lat, src_lon)
    out = regrid.conservative(field, "lat", "lon", 0.1, dst_lat, dst_lon)
    assert (out.values.sum() * 0.25**2) == pytest.approx(field.values.sum() * 0.1**2, rel=1e-5)


def test_conservative_nan_cover_threshold():
    src = 0.1 * np.arange(10) + 0.05
    data = np.full((10, 10), 5.0)
    data[:, :4] = np.nan  # the west 0.4 degrees have no data (sea)
    da = _da(data, src, src)
    dst = np.array([0.125, 0.375, 0.625, 0.875])
    out = regrid.conservative(da, "lat", "lon", 0.1, dst, dst, min_cover=0.5)
    assert np.isnan(out.values[:, 0]).all()  # cell [0, 0.25]: no valid data
    assert np.isnan(out.values[:, 1]).all()  # cell [0.25, 0.5]: only 0.1 of 0.25 (40 percent) is valid, below 50
    assert np.allclose(out.values[:, 2:], 5.0)  # fully valid cells keep their value


def test_conservative_matches_brute_force_supersampling():
    """Independent method: split every 0.1 cell into 20 x 20 sub-cells and average those inside each target cell."""
    rng = np.random.default_rng(7)
    src_lat = 20.0 + 0.1 * np.arange(30)
    src_lon = 80.0 + 0.1 * np.arange(40)
    field = rng.normal(size=(2, 30, 40))
    da = xr.DataArray(
        field, dims=("time", "lat", "lon"), coords={"time": [0, 1], "lat": src_lat, "lon": src_lon}
    )  # fmt: skip
    dst_lat = np.array([20.5, 21.0, 21.5])  # cells [20.375, 20.625) etc. do not line up with the 0.1 cells
    dst_lon = np.array([80.75, 81.5, 82.25])
    out = regrid.conservative(da, "lat", "lon", 0.1, dst_lat, dst_lon)
    f = 20
    fine = np.repeat(np.repeat(field, f, axis=1), f, axis=2)
    step = 0.1 / f
    fine_lat = src_lat[0] - 0.05 + step / 2 + step * np.arange(fine.shape[1])
    fine_lon = src_lon[0] - 0.05 + step / 2 + step * np.arange(fine.shape[2])
    for a, la in enumerate(dst_lat):
        for b, lo in enumerate(dst_lon):
            mi = np.abs(fine_lat - la) < 0.125
            mj = np.abs(fine_lon - lo) < 0.125
            ref = fine[:, mi][:, :, mj].mean(axis=(1, 2))
            assert out.values[:, a, b] == pytest.approx(ref, abs=1e-5)


def test_conservative_edge_cell_with_partial_cover_is_masked():
    src = 0.1 * np.arange(10) + 0.05
    da = _da(np.full((10, 10), 3.0), src, src)
    dst = np.array([0.125, 0.875, 1.125])  # last cell [1.0, 1.25] lies entirely outside the source
    out = regrid.conservative(da, "lat", "lon", 0.1, dst, dst, min_cover=0.5)
    assert np.allclose(out.values[:2, :2], 3.0)
    assert np.isnan(out.values[2, :]).all() and np.isnan(out.values[:, 2]).all()


def test_block_index_cell_owns_lower_edge():
    src = np.array([7.5, 8.5, 9.5])  # cells [7,8), [8,9), [9,10)
    idx = regrid.block_index(src, 1.0, np.array([6.75, 7.0, 7.75, 8.0, 9.75, 10.0]))
    assert idx.tolist() == [-1, 0, 0, 1, 2, -1]


def test_block_assign_replicates_without_interpolating():
    src_lat = np.array([7.5, 8.5])
    src_lon = np.array([67.5, 68.5])
    da = _da([[1, 2], [3, 4]], src_lat, src_lon)
    lat = np.array([7.0, 7.25, 8.0, 8.75, 9.0])
    lon = np.array([67.0, 68.0, 68.75])
    out = regrid.block_assign(da, "lat", "lon", 1.0, lat, lon)
    assert out.shape == (5, 3)
    assert out.values[0].tolist() == [1, 2, 2]  # lat 7.0 owned by the 7-8 cell
    assert out.values[2].tolist() == [3, 4, 4]  # lat 8.0 owned by the 8-9 cell
    assert np.isnan(out.values[4]).all()  # lat 9.0 is outside the coarse grid


def test_select_nodes_handles_descending_latitude_and_rejects_other_lattices():
    lat, lon = regrid.imd_axes()
    src_lat = np.arange(38.75, 5.9, -0.25)
    src_lon = np.arange(66.0, 100.6, 0.25)
    da = _da(src_lat[:, None] * 1000 + src_lon[None, :], src_lat, src_lon)
    out = regrid.select_nodes(da, "lat", "lon", lat, lon)
    assert out.shape == (129, 135)
    assert out.sel(lat=10.5, lon=77.25).item() == pytest.approx(10.5 * 1000 + 77.25)
    shifted = _da(np.zeros((len(src_lat), len(src_lon))), src_lat + 0.1, src_lon)
    assert not regrid.is_same_lattice(shifted, "lat", "lon", lat, lon)
    with pytest.raises(ValueError):
        regrid.select_nodes(shifted, "lat", "lon", lat, lon)


def test_relative_humidity():
    assert regrid.relative_humidity(25.0, 25.0) == pytest.approx(100.0)
    assert regrid.relative_humidity(30.0, 20.0) == pytest.approx(54.8, abs=1.0)
    assert regrid.relative_humidity(10.0, 20.0) == 100.0  # dew point above air temperature is clipped


# --- cubes ---------------------------------------------------------------------------------------------------------


def _write_era5_file(root, group, year, name, fill):
    lat = np.arange(38.75, 5.9, -0.25)
    lon = np.arange(66.0, 100.6, 0.25)
    days = pd.date_range(f"{year}-01-01", periods=3)
    ds = xr.Dataset(
        {n: (("valid_time", "latitude", "longitude"), np.full((3, lat.size, lon.size), v, dtype="float32"))
         for n, v in zip(name, fill, strict=True)},
        coords={"valid_time": days, "latitude": lat, "longitude": lon, "number": 0},
    )  # fmt: skip
    path = root / "data" / "raw" / "era5" / group
    path.mkdir(parents=True, exist_ok=True)
    ds.to_netcdf(path / f"{year}.nc")


def test_era5_year_converts_units(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGHDRISTI_ROOT", str(tmp_path))
    _write_era5_file(tmp_path, "max", 2024, ["t2m", "cape"], [303.15, 500.0])  # 30 C
    _write_era5_file(tmp_path, "sum", 2024, ["tp"], [0.0125])  # 12.5 mm
    _write_era5_file(
        tmp_path, "mean", 2024, ["t2m", "d2m", "u10", "v10", "msl", "sp", "tcwv", "swvl1"],
        [303.15, 293.15, 3.0, 4.0, 101300.0, 100000.0, 40.0, 0.3],
    )  # fmt: skip
    lat, lon = regrid.imd_axes()
    report = {"out_of_range": {}, "valid_days": {}, "total_days": 0}
    ds = cube._era5_year(2024, lat, lon, report)
    assert ds is not None and ds.sizes == {"time": 366, "lat": 129, "lon": 135}
    first = ds.isel(time=0, lat=10, lon=10)
    assert first["tmax"].item() == pytest.approx(30.0, abs=1e-3)
    assert first["rain"].item() == pytest.approx(12.5, abs=1e-3)
    assert first["mslp"].item() == pytest.approx(1013.0)
    assert first["wind_vecmean"].item() == pytest.approx(5.0)
    assert first["rh"].item() == pytest.approx(55.0, abs=1.5)
    assert np.isnan(ds["tmin"].values).all()  # no min file: NaN, not zero
    assert np.isnan(ds["rain"].isel(time=10).values).all()  # days the file does not cover stay NaN
    assert report["valid_days"]["rain"] == 3 and report["valid_days"]["tmin"] == 0
    assert report["out_of_range"]["tmax"] == 0


def test_write_cube_appends_years_and_reads_back(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGHDRISTI_ROOT", str(tmp_path))
    lat = np.array([10.0, 10.25, 10.5])
    lon = np.array([70.0, 70.25])

    def year(y, base):
        days = cube.calendar_year(y)
        data = np.full((days.size, 3, 2), base, dtype="float32")
        return xr.Dataset({"rain": (("time", "lat", "lon"), data)}, coords={"time": days, "lat": lat, "lon": lon})

    static = xr.DataArray(np.arange(6, dtype="int32").reshape(3, 2), dims=("lat", "lon"), name="cell_id").to_dataset()
    path = cube.write_cube("t", iter([year(2023, 1.0), year(2024, 2.0)]), {"title": "t"}, static=static)
    out = cube.open_cube("t")
    assert path.name == "t.zarr" and out.sizes["time"] == 365 + 366
    assert out.time.to_index().is_monotonic_increasing and out.time.to_index().is_unique
    assert out.rain.sel(time="2023-06-01").mean().item() == 1.0
    assert out.rain.sel(time="2024-02-29").mean().item() == 2.0
    assert out.cell_id.values.tolist() == [[0, 1], [2, 3], [4, 5]]
    assert out.attrs["title"] == "t"
    with pytest.raises(ValueError):
        cube.write_cube("empty", iter([]), {})
