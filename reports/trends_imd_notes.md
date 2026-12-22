# RQ1 trends: what the numbers say (2026-12-21)

Tables and maps are in `trends_imd.md`. Question: are extreme-rainfall days becoming more frequent in India, and
where? Humid-heat days, the other half of RQ1, are **not done**: they need humidity, and the ERA5 downloads that
carry it are still queued at Copernicus.

**Correction, 2026-12-22:** finding 1 below does not survive a cross-check. The rise is a step in the 1970s, there is no
trend since 1981, and ERA5-Land does not show it. See `climate_notes.md`.

## Findings

1. **Heavy rain has increased in central and peninsular India, but as a step, not a steady climb.** Days at or above
   150 mm summed over the central-India box rose from 195 a year in the first half of 1951-2015 to 290 in the second
   (Sen +25.6 per decade, p < 0.001), the same direction as Roxy et al. (2017); with the record extended to 2025 the
   slope is +18.6 per decade. The decade means are 155, 170, 232, 282, 265, 333, 255, 281 (1950s to 2020s): a jump in
   the 1970s and 1980s, then a plateau, with the 2010s below the 2000s. Pettitt finds a break at 1981 for this series
   and in the P99 series at 1984 (Central India, West Bengal and Gangetic plain), 1988 (Ghats, northwest) and 1989 (peninsular interior).
2. **The per-cell picture is mixed, and mostly about intensity.** After the FDR correction 15 to 26% of cells still
   show a significant trend in each index (25 to 32% uncorrected). Rain per wet day rises in 806 cells and falls in
   449; wet days fall in 736 cells and rise in 432: fewer, heavier rain days. The annual-total map shows drying across
   the Gangetic plain (Uttar Pradesh, Bihar), the northeast and Kerala, and wetting in Gujarat, western Rajasthan, the
   northern Ghats and the Telangana/Andhra interior. Days above a cell's 99th percentile are 0 to 2 a year, so a
   single-cell test has little power (only 2.8% of cells significant after FDR); the regional aggregate is where that
   index shows its signal.
3. **Regional P99 days:** up in Central India (+0.034 per cell-year per decade, p < 0.001), the Gangetic plain and West
   Bengal (+0.046, p < 0.001), the Ghats (+0.047, p 0.035) and the peninsular interior (+0.057, p 0.001); not in the
   northeast (+0.004, p 0.89) and only weakly in the northwest (+0.024, p 0.10).
4. **Northeast India is going the other way for totals.** JJAS rainfall is down 22 mm per decade (p 0.059), the
   50-year one-day rainfall has fallen (ratio 0.92, 95% interval 0.86 to 0.99), yet the count of 150 mm days rises
   (+16 per decade, p 0.015). Fewer wet days with a heavy tail is consistent with both; this region is the deep dive
   for the project and deserves a station-level look.
5. **Return levels (1991-2025 over 1951-1990, 50-year one-day rainfall):** Ghats 1.11 (1.02 to 1.19), peninsular
   interior 1.13 (1.03 to 1.23), northwest 1.08 (0.98 to 1.18), central 1.01 (0.96 to 1.08), West Bengal and Gangetic
   plain 0.99 (0.91 to 1.08). Only the two southern regions are clearly heavier; central India's frequent heavy days
   do not mean its rarest events got heavier.
6. **Temperature (context, below 1,000 m, native 1-degree nodes):** the India mean rises +0.076 (Tmax) and +0.071
   (Tmin) degrees C per decade over 1951-2025; since 1980 Tmin rises +0.157 per decade. Pettitt places a break in
   1999 (Tmax, +0.35 C) and 1998 (Tmin, +0.40 C). 65% (Tmax) and 46% (Tmin) of the 263 nodes are significant after FDR.

## Caveats: read these before quoting any number

- **Observing system.** The gridded product is built from a gauge network that changed over time, and the interpolation
  gets less smooth as stations are added. The step in heavy-rain days (1970s to 1980s) and the Pettitt breaks that
  cluster in 1981-1989 could be partly observing-system changes. This is not tested: the data carry no per-year gauge
  counts. The valid-cell count of the box is constant (1,889 to 1,890 of 1,890), so it is not a coverage artifact, but
  that does not rule out density effects. An independent check (ERA5 daily precipitation once it arrives, or IMD
  station data) is the first thing to do before this goes in a write-up.
- **Mann-Kendall assumes no step.** Hamed-Rao corrects for autocorrelation, not for a step change; a step makes the test
  report a trend with more confidence than the data deserve. Treat the p-values for the regions with a Pettitt break as
  optimistic.
- **Regions are my rectangles**, not homogeneous rainfall regions, and they overlap (the Gangetic box lies inside the
  central one). A proper regionalisation (clustering) is still to do.
- **FDR and spatial dependence.** Benjamini-Hochberg is valid for positively dependent tests, which neighbouring cells
  are, but the effective number of independent cells is far below 4,900; the dots are clusters, not independent findings.
- **Return levels** pool up to 100 randomly chosen cells per region (each divided by its mean) and resample years only;
  the GEV shape is re-estimated in every resample, so its uncertainty is in the interval, but the pooling assumes the
  cells share a distribution once normalised.
- **Temperature** is a 1-degree product with its own breaks (the 1998-99 step is the same era as the Tmin slope change
  noted during QC); it is shown as context, not as a finding about heat.
- Central India box 18-28 N, 74.5-86.5 E approximates Roxy et al.'s domain; I did not verify their exact definition, so
  this is a comparison of direction and size, not a replication.

## Next

Independent precipitation check (ERA5), a regionalisation, humid-heat days from ERA5 humidity, and a station-level look
at the northeast.
