# Forecast bands: what the numbers say (2026-12-21)

Tables are in `quantiles.md`, the raw scores in `quantiles_scores.csv`. Same 100 locations and Aug 2024 to Jul 2025
window as the point scorecard; temperature below 1000 m. QS skill is relative to the climatological band.

## Findings

1. **LightGBM bands are sharper than a fixed-width band, and too narrow.** Uncalibrated QS skill beats the ridge band
   everywhere (Tmax day 1: 0.41 against 0.34; Tmin 0.40 against 0.31), but the nominal 80% interval covered only
   62-74% of observations (50% interval: 35-45%). A band a user reads as "8 times in 10" has to be calibrated, so the
   uncalibrated version is not what the website should show.
2. **Conformal calibration fixes the coverage for temperature.** After widening by the error of the newest 90 training
   days, the 80% interval covers 77-80% (seen locations) and 76-79% (unseen) for both temperatures, and the 50% interval
   covers 46-50%. Calibration costs sharpness (width at day 1, Tmax: 2.7 to 3.4 degrees).
3. **Tmax calibrated bands still win; Tmin calibrated bands do not.** Tmax at seen locations beats the ridge band at
   every lead (p < 0.02); at unseen locations it ties it (p 0.07 to 0.99) while still far ahead of climatology
   (p < 0.001). For Tmin the calibrated band is no better than the ridge band at seen locations and worse at unseen
   locations for days 1, 5 and 7 (p < 0.04): the calibration widens it more than its skill justifies. Unseen-location
   Tmin skill at day 7 is not distinguishable from climatology (CI -0.04 to 0.11).
4. **Rain: the quantile model is much better than the ridge band, but coverage is not a valid check for it.** QS skill
   0.26 / 0.24 / 0.22 / 0.20 at days 1/3/5/7 (ridge band 0.06 to 0.00; p < 0.001 at every lead). Rain is zero on most
   days, so P10 and P25 are 0 and the "interval" includes its edge: even the climatological band reports 79% and 61%
   for nominal 80% and 50%. Conformal calibration assumes a continuous outcome, so on rain it only widens the band
   (QS skill 0.26 to 0.24) without a real coverage gain. Use the uncalibrated rain quantiles, and describe them by
   pinball loss, not by "80% coverage".

## Caveats

- One year of NWP, 100 locations, so the band is calibrated on very little: the 90 calibration days are the preceding
  three months, a different season from the test month for much of the year. A season-matched or longer calibration
  window (the longer NWP archive when it arrives) should help Tmin in particular.
- Unseen-location calibration uses seen locations' errors, which understates the error at places never seen; the
  slight under-coverage there (76-79% for a nominal 80%) is that effect.
- QS is cut off at P10-P90 and so is a coarse stand-in for CRPS; differences between methods are meaningful, the
  absolute values are not comparable with published CRPS.
- Quantiles are fitted independently and then sorted to stop them crossing. Nothing joins the points into a spatial or
  temporal field, so the bands cannot say how likely it is that a whole district stays dry.

## What goes on the website

Tmax and Tmin as a P10-P50-P90 band from the calibrated models for seen locations, and the unseen-location variant for
the other cells; rain as P50 and P90 with no coverage claim. Not wired up yet: the database still holds the placeholder
forecast, and the daily pipeline that would fit and write these does not exist.
