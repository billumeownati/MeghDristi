# Data cubes on the IMD 0.25 degree grid

Build with `uv run --no-sync meghdristi data cube imd|era5|era5land|all`. Output: `data/interim/cube/<name>.zarr`
(git-ignored). Each build starts from scratch. Open with `meghdristi.data.cube.open_cube("imd")`.

| Cube | Variables | Native resolution | Method onto the 129 x 135 IMD grid |
|---|---|---|---|
| `imd` | rain, tmax, tmin, 1951-2025 | rain 0.25; temperature **1.0** | rain as is; temperature: each cell takes the 1 degree cell containing its centre (not interpolated) |
| `era5` | tmax, tmin, t2m_mean, d2m_mean, rh, u10, v10, wind_vecmean, mslp, sp, tcwv, swvl1, cape_max, rain | 0.25 | exact node selection, no interpolation (ERA5 shares the IMD lattice); NaN for any variable whose file is not downloaded yet |
| `era5land` | tmax_land, tmin_land (deep-dive box) | 0.1 | exact area-weighted average into each 0.25 cell, needing >= 50 % of the cell covered by valid land cells |

Conventions: dims `(time, lat, lon)`, float32, a continuous daily calendar (a day a source lacks is NaN, never filled),
and a `cell_id` layer (-1 = not a land cell) that is the `cells` table id and the position in `web/data/cells.json`.
Chunks are 365 days x 43 x 45 cells. Full load of one IMD variable (27,394 days) takes about 3 s.

## ERA5-Land cube: status and checks

Built 2026-12-21 from the first file only (`land_max` 1981), so it holds `tmax_land` for 1981 and `tmin_land` is empty.
Rebuild with `data cube era5land` as `land_max` and `land_min` files arrive (a rebuild takes seconds).

- Grid: 33 x 47 cells (21.5-29.5 N, 86.0-97.5 E), 1,504 with data. Cells with less than half their area covered by valid
  land stay NaN; two IMD land cells fall in that group (coastal cells in the Bay of Bengal).
- Correctness: matches an independent brute-force average (each 0.1 degree cell split into 400 sub-cells) to within
  0.001 C on 148 random cells; the regridder is also tested against the same brute force on synthetic fields.
- Against IMD tmax in 1981 (IMD is the 1 degree product): bias ERA5-Land minus IMD is -0.8 C below 200 m, -2.8 C at
  200-1000 m, -9.3 C at 1000-2500 m and -22.7 C above 2500 m. The same mountain disagreement seen between ERA5 and IMD.
  ERA5 and ERA5-Land are not independent of each other, so this is a strong hint about IMD temperature in the mountains,
  not proof; stations would settle it.

## Things to keep in mind

- **Temperatures outside the land mask exist** (the 1 degree cells straddle coasts). Select `cell_id >= 0` for analysis.
- **IMD temperature has no 0.25 degree information.** Any 0.25 degree skill or downscaling claim on tmax/tmin needs
  evaluation at the native 1 degree scale, or on stations.
- **IMD vs ERA5 tmin disagree strongly in the mountains** (2024, 4,897 land cells): bias ERA5 minus IMD is
  +1.7 C below 200 m, +1.4 C at 200-1000 m, -4.7 C at 1000-2500 m and **-21.8 C above 2500 m** (RMSE 23 C). Below 1000 m
  RMSE is about 2.2 C. Daily anomalies agree well (correlation 0.955). Treat IMD temperature above about 1000 m as unreliable
  for cell-level work until checked against stations.
- **Rain day mismatch:** IMD rain is a 24 h total ending 08:30 IST; ERA5 rain here is a 00:00-24:00 IST total. Compare
  on multi-day totals, or fetch hourly ERA5 for exact alignment.
- `rh` is computed from daily-mean temperature and dew point, and `wind_vecmean` is the speed of the daily-mean vector
  (it underestimates the mean of hourly speeds). Both are noted in the cube attributes.
- ERA5 files still downloading appear in the cube only after you rerun `data cube era5`.
