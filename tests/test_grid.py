import numpy as np
import xarray as xr

from meghdrishti.data.grid import land_cells


def test_land_cells_picks_cells_valid_at_any_time():
    data = np.full((3, 2, 2), np.nan)
    data[1, 0, 1] = 5.0  # valid on one day only
    data[:, 1, 0] = 0.0  # always valid
    da = xr.DataArray(
        data,
        dims=("time", "lat", "lon"),
        coords={"time": [0, 1, 2], "lat": [10.0, 10.25], "lon": [70.0, 70.25]},
    )
    cells = land_cells(da)
    assert cells.tolist() == [[10.0, 70.25], [10.25, 70.0]]
