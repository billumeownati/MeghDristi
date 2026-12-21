"""Regridding onto the IMD 0.25 degree rainfall grid, using numpy only.

Three cases come up and each gets the method that adds no false information:

* ERA5 is on a 0.25 degree lattice whose nodes coincide with the IMD rain nodes, so it is simply selected
  (`select_nodes`): no interpolation, values are untouched.
* ERA5-Land (0.1 degree) is averaged into each 0.25 degree cell with exact overlap weights (`conservative`), which
  preserves the area mean. A target cell needs at least `min_cover` of its area covered by valid source cells.
* IMD temperature is a 1 degree product. Each 0.25 degree cell takes the value of the 1 degree cell that contains
  its centre (`block_assign`). That is piecewise constant, not interpolated, so no resolution is invented; the
  cube records `native_resolution = 1.0` on those variables.

All axes are 1-D arrays of cell centres. Cells are half-open: a cell owns its lower edge.
"""

from __future__ import annotations

import numpy as np
import xarray as xr

IMD_STEP = 0.25
# IMD rainfall lattice (cell centres): 129 x 135 cells.
IMD_LAT = 6.5 + IMD_STEP * np.arange(129)
IMD_LON = 66.5 + IMD_STEP * np.arange(135)
EPS = 1e-6


def imd_axes() -> tuple[np.ndarray, np.ndarray]:
    return IMD_LAT.copy(), IMD_LON.copy()


def subgrid(bbox: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """IMD nodes inside bbox = (lon_min, lat_min, lon_max, lat_max), edges included."""
    lon_min, lat_min, lon_max, lat_max = bbox
    lat = IMD_LAT[(lat_min - EPS <= IMD_LAT) & (lat_max + EPS >= IMD_LAT)]
    lon = IMD_LON[(lon_min - EPS <= IMD_LON) & (lon_max + EPS >= IMD_LON)]
    return lat, lon


def _sorted_dim(da: xr.DataArray, dim: str) -> xr.DataArray:
    return da.sortby(dim) if da[dim].size > 1 and da[dim].values[0] > da[dim].values[-1] else da


def select_nodes(da: xr.DataArray, lat_dim: str, lon_dim: str, lat: np.ndarray, lon: np.ndarray) -> xr.DataArray:
    """Pick the target nodes out of a source on the same lattice. Raises if any node is not exactly present."""
    da = _sorted_dim(_sorted_dim(da, lat_dim), lon_dim)
    for dim, target in ((lat_dim, lat), (lon_dim, lon)):
        have = da[dim].values
        idx = np.searchsorted(have, target)
        idx = np.clip(idx, 0, have.size - 1)
        if not np.allclose(have[idx], target, atol=EPS):
            raise ValueError(f"{dim}: source nodes do not contain every target node (not the same lattice)")
    return da.sel({lat_dim: lat, lon_dim: lon}, method="nearest", tolerance=EPS)


def is_same_lattice(da: xr.DataArray, lat_dim: str, lon_dim: str, lat: np.ndarray, lon: np.ndarray) -> bool:
    """True when every target node is present in the source, so `select_nodes` can be used."""
    try:
        select_nodes(da, lat_dim, lon_dim, lat, lon)
    except ValueError:
        return False
    return True


def overlap_weights(src: np.ndarray, src_step: float, dst: np.ndarray, dst_step: float) -> np.ndarray:
    """(n_dst, n_src) fraction of each destination cell covered by each source cell along one axis."""
    s_lo = (src - src_step / 2)[None, :]
    s_hi = (src + src_step / 2)[None, :]
    d_lo = (dst - dst_step / 2)[:, None]
    d_hi = (dst + dst_step / 2)[:, None]
    overlap = np.clip(np.minimum(s_hi, d_hi) - np.maximum(s_lo, d_lo), 0.0, None)
    return overlap / dst_step


def conservative(
    da: xr.DataArray,
    lat_dim: str,
    lon_dim: str,
    src_step: float,
    lat: np.ndarray,
    lon: np.ndarray,
    dst_step: float = IMD_STEP,
    min_cover: float = 0.5,
) -> xr.DataArray:
    """Area-weighted mean of the valid source cells inside each target cell (NaN-aware).

    The result is NaN where less than `min_cover` of the target cell's area is covered by valid source cells.
    """
    da = da.transpose(..., lat_dim, lon_dim)
    wy = overlap_weights(da[lat_dim].values, src_step, lat, dst_step)
    wx = overlap_weights(da[lon_dim].values, src_step, lon, dst_step)
    data = da.values.astype("float64")
    valid = np.isfinite(data)
    filled = np.where(valid, data, 0.0)
    num = np.einsum("ay,...yx,bx->...ab", wy, filled, wx, optimize=True)
    cover = np.einsum("ay,...yx,bx->...ab", wy, valid.astype("float64"), wx, optimize=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(cover >= min_cover - EPS, num / np.where(cover > 0, cover, np.nan), np.nan)
    coords = {d: da[d] for d in da.dims if d not in (lat_dim, lon_dim) and d in da.coords}
    coords[lat_dim] = lat
    coords[lon_dim] = lon
    return xr.DataArray(out.astype("float32"), dims=da.dims, coords=coords, attrs=da.attrs, name=da.name)


def block_index(src: np.ndarray, src_step: float, dst: np.ndarray) -> np.ndarray:
    """Index of the source cell containing each target node (cells own their lower edge); -1 if outside."""
    lo = src[0] - src_step / 2
    idx = np.floor((dst - lo) / src_step + EPS).astype(int)
    idx[(idx < 0) | (idx >= src.size)] = -1
    return idx


def block_assign(
    da: xr.DataArray, lat_dim: str, lon_dim: str, src_step: float, lat: np.ndarray, lon: np.ndarray
) -> xr.DataArray:
    """Give each target cell the value of the coarse cell containing its centre; NaN outside the coarse grid."""
    da = _sorted_dim(_sorted_dim(da, lat_dim), lon_dim).transpose(..., lat_dim, lon_dim)
    iy = block_index(da[lat_dim].values, src_step, lat)
    ix = block_index(da[lon_dim].values, src_step, lon)
    data = da.values
    out = data[..., np.clip(iy, 0, None)[:, None], np.clip(ix, 0, None)[None, :]].astype("float32")
    out[..., iy < 0, :] = np.nan
    out[..., :, ix < 0] = np.nan
    coords = {d: da[d] for d in da.dims if d not in (lat_dim, lon_dim) and d in da.coords}
    coords[lat_dim] = lat
    coords[lon_dim] = lon
    return xr.DataArray(out, dims=da.dims, coords=coords, attrs=da.attrs, name=da.name)


# --- unit harmonisation ------------------------------------------------------------------------------------------


def kelvin_to_celsius(x):
    return x - 273.15


def relative_humidity(t_c, td_c):
    """Relative humidity in percent from air and dew-point temperature (Magnus form, over water), clipped to 0-100."""
    a, b = 17.625, 243.04
    rh = 100.0 * np.exp(a * td_c / (b + td_c) - a * t_c / (b + t_c))
    return np.clip(rh, 0.0, 100.0)
