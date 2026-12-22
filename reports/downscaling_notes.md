# Reading the downscaling results

Tables: [downscaling.md](downscaling.md). Code: `src/meghdristi/models/downscale.py`. Run:
`meghdristi data downscale-fields`, then `meghdristi models downscale`.

Box: Northeast India and West Bengal (21.5-29.5 N, 85.8-97.5 E). Trained on 2001-2014, tuned on 2015-2016, scored on
2017-2019. Nothing here is used by the website or the daily forecast.

## Temperature: ERA5 (0.25 degree) to ERA5-Land (0.1 degree)

- **At places with a known past, most of the skill is memory.** Adding each pixel's usual monthly offset to the
  interpolated ERA5 value takes maximum-temperature RMSE from 2.02 to 1.02 degC. LightGBM on top takes it to 0.90
  (11.8% better than the offset alone; 8.3% for minimum temperature).
- **At places left out, the gain over physics is modest.** Against a fitted lapse rate, LightGBM is 10.3% better for
  maximum and 5.0% better for minimum temperature.
- **That gain is not sharper terrain detail.** At places left out, the pattern correlation is 0.67 for both LightGBM
  and the fitted lapse rate for maximum temperature, and 0.69 against 0.71 for minimum temperature. The model mainly
  removes error at the 55 km scale and above.
- **No gain on the coldest days.** On the coldest 5% of days, minimum-temperature RMSE at places left out is 1.62 degC
  for LightGBM and 1.58 for the fitted lapse rate. Between 1,000 and 3,000 m it is also slightly behind (1.67 against
  1.64).

## Rain: ERA5 to IMD observations

The headline number misleads, so read it with the heavy-rain columns.

- LightGBM alone lowers RMSE by 14% against ERA5, but forecasts rain of 64.5 mm or more 0.12 times as often as it
  happens, and reproduces 6% of the very-wet-day total. It is a smoothed average and is no use for extremes.
- With quantile mapping on top, heavy rain comes back (frequency 0.86, very-wet-day share 0.84, critical success
  index 0.15 against ERA5's 0.13), and the RMSE gain shrinks to under 2%. Mean absolute error stays 13% lower.
- Quantile mapping of ERA5 alone restores heavy rain too (frequency 0.95), with a worse RMSE than ERA5 itself.

## What these results do not show

- ERA5-Land is a land model driven by ERA5, not a measurement. Matching it says nothing about which of the two is
  right on the ground, and no station data was used.
- Both ERA5 products were taken from Google Earth Engine's daily collections, which use UTC days and, for ERA5, end in
  July 2020. IMD's rain day ends at 08:30 IST, so ERA5 is shifted by one day for rain.
- Only gradient boosting was tried. A convolutional model (U-Net) that sees neighbouring cells might place the detail
  better; it has not been built.
