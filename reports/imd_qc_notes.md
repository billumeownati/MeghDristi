## 6. Interpretation and decisions (written 2026-12-20; item 8 added 2026-12-21)

**Overall: the IMD files are usable as they are.** No data were masked. What to know before modelling:

1. **Completeness and ranges are clean.** All 75 years have the right number of days, no duplicate or unordered dates, no
   negative rain, no temperature outside physical limits, and no day-to-day temperature jumps above 15 C. Three
   cell-days have tmin > tmax out of about 9 million; left as is.
2. **Rainfall extremes look real.** The largest values cluster at 25.25 N, 91.25 E, the Cherrapunji/Mawsynram area of
   Meghalaya, among the wettest places on earth: 979 mm on 2022-06-17 matches the widely reported mid-June 2022 deluge there,
   and the 689 mm on 2023-12-18 at 8.5 N, 78.0 E (the Thoothukudi area of southern Tamil Nadu) matches that month's floods. One value to check by hand:
   822 mm on 2001-10-06 at 22.25 N, 79.0 E (central India), which is unusual for that region and month.
3. **Repeated rain values are a minor dry-season artefact.** 1,734 cell-years have the same positive value for 3 or
   more days, mostly runs of 3-4 days at a small value (often 2.0 mm) in February and March, worst in 2012, 2011 and 1961
   (up to about 3% of cells). This looks like single-station values spread by the interpolation. It does not touch monsoon or
   extreme rainfall; left unmasked.
4. **Rainfall is homogeneous at the all-India scale** (no significant break in annual or June-September totals).
   About 17-19% of individual cells show a Pettitt break, but their break years are scattered and the share falls to
   2-4% after removing the linear trend, so this is trend and decadal variability, not a data discontinuity.
5. **Maximum temperature: steady warming, no discontinuity.** A step shows up around 1998 (+0.4 C), but it vanishes after
   detrending (p=1.0, 0 of 360 cells), so it is the trend, not an artefact. Warming is about +0.09 C/decade.
6. **Minimum temperature: a change of slope near 1997 that the IMD data alone cannot explain.** The area mean is flat
   or slightly cooling to 1997 (about -0.04 C/decade) and then warms quickly (+0.13 C/decade). 52% of the cells with
   a break have it within 2 years of 1997, and it survives restricting to the 334 cells that report in every year, so
   it is not caused by the number of reporting cells. It may be real (the 1997-98 climate shift) or an
   instrument/processing change; I cannot tell which. **Open item:** compare with ERA5 minimum temperature once that
   download completes.
7. **The temperature network is small and uneven.** The 1-degree grid has about 360 cells, 334 before 1969 and 362 right
   after (+20 cells in 1969), then drifting between 341 and 362. The area-mean anomalies are computed against each
   cell's own mean to limit the effect of this.

8. **Zero-filled rainfall (added after the exploratory analysis found it).** Item 1 above said the files were clean on
   range and calendar checks, and they are, but those checks cannot see a gap that the grid filled with 0 mm. The new
   check counts cell-years whose whole-year rain is exactly zero: see section 2. These cells cannot be trusted for dry
   days. The same years, 2011 and 2012, stand out in the repeated-value check of item 3, so the two may share a cause; I have not tested that.

### Decisions that follow

- Train and evaluate the models on 1981-2025 data as planned; the pre-1981 temperature record is used for the long-term trend
  analysis (RQ1) only.
- For the RQ1 minimum-temperature trend, report sensitivity to the start year (1951, 1971, 1981) and state the 1997 slope
  change instead of quoting one linear trend.
- Keep the repeated-rain values and the 3 tmin > tmax days unmasked; revisit if a model residual points at them.
- Treat the all-zero cell-years as missing rain, and drop cells that are zero in at least 90% of the years from rain
  training and scoring (`imd_zero_filled_cells.csv` lists them, with `always_zero`). Nothing is masked in the cubes yet.
