# Reading the downscaling results

Tables: [downscaling.md](downscaling.md). Code: `src/meghdristi/models/downscale.py` (baselines and LightGBM) and
`unet.py` (the network). Run: `meghdristi data downscale-fields`, `meghdristi models unet`,
`meghdristi models unet-unseen`, then `meghdristi models downscale`.

Box: Northeast India and West Bengal (21.5-29.5 N, 85.8-97.5 E). Trained on 2001-2014, tuned on 2015-2016, scored on
2017-2019. Nothing here is used by the website or the daily forecast.

"Places with a known past" means the model trained on earlier years at the same pixels. "Places left out" means whole
2 degree blocks were hidden from training in turn.

## Where the past is known, the U-Net is the best method tried

- **Temperature.** Against LightGBM on top of each pixel's monthly offset, the matching U-Net lowers RMSE by 16% for
  maximum (0.90 to 0.75 degC) and 12% for minimum temperature (0.84 to 0.74).
- **It does not need the offsets.** The plain U-Net is as good or better (0.74 and 0.68 degC): it learns each place's
  usual correction itself. On the coldest 5% of days it is at 1.04 degC against 1.30 for LightGBM with offsets.
- **Rain.** 5% lower RMSE than LightGBM. With quantile mapping on top, it is 9% better than ERA5 while keeping heavy
  rain (64.5 mm forecast 0.85 times as often as observed, very-wet-day total 0.84, critical success index 0.19 against
  ERA5's 0.13). LightGBM with the same mapping gained under 2% over ERA5.

## Where the past is not known, the first U-Net failed and a changed one works

The first network, given latitude and longitude and always shown the whole box, was 71% worse than LightGBM for maximum
temperature (RMSE 2.15 against 1.26 degC, worse even than plain interpolation at 2.02) and 30% worse for minimum
temperature (1.55 against 1.20). It placed the fine pattern well but not the overall level, leaving round hot patches in
the map (`downscaling_maps.png`, "U-Net, place left out").

Three changes were compared on the tuning years only, at the left-out blocks (`unet_unseen.csv`, two of the five
folds; `meghdristi models unet-unseen`):

| Network | Tuning-year RMSE, degC |
|---|---|
| as first built | 2.00 |
| no latitude or longitude | 1.68 |
| no latitude or longitude, trained on random patches | 0.98 (chosen) |
| the same, with half as many channels | 1.09 |

Removing position helped less than I expected. Most of the gain came from training on random patches.

On the test years, the chosen network at places left out:

- **Beats LightGBM.** RMSE 1.18 against 1.26 degC for maximum temperature (6.3% better, 95% interval 5.2 to 7.3%) and
  1.05 against 1.20 for minimum (12.4% better, 11.8 to 13.0%). On the hottest 5% of days, 1.24 against 1.42; on the
  coldest, 1.49 against 1.62.
- **Gains in the hills, not on the plains.** Above 1,000 m it is well ahead (for example 1.45 against 1.73 degC for
  maximum temperature at 1,000-3,000 m). Below 200 m LightGBM is still better (0.86 against 0.95 for maximum, 0.80
  against 0.86 for minimum).
- **Places the detail better.** Correlation of the fine pattern with ERA5-Land is 0.87 against 0.67.

For rain the first U-Net is only 1% better than LightGBM at places left out, and both miss almost all heavy rain there.
The changes above were not tried for rain.

## Temperature, LightGBM against simple methods

- **At places with a known past, most of the skill is memory.** Adding each pixel's usual monthly offset to the
  interpolated ERA5 value takes maximum-temperature RMSE from 2.02 to 1.02 degC. LightGBM on top takes it to 0.90
  (11.8% better than the offset alone; 8.3% for minimum temperature).
- **At places left out, the gain over physics is modest.** Against a fitted lapse rate, LightGBM is 10.3% better for
  maximum and 5.0% better for minimum temperature, without placing terrain detail any better, and with no gain on the
  coldest 5% of days.

## Rain: read the heavy-rain columns

A model trained for squared error lowers RMSE by forecasting a smooth average. LightGBM alone forecasts rain of
64.5 mm or more 0.12 times as often as it happens, the U-Net 0.30 times. Neither is much use for extremes without the
quantile mapping.

## What these results do not show

- ERA5-Land is a land model driven by ERA5, not a measurement. Matching it says nothing about which of the two is
  right on the ground, and no station data was used.
- Both ERA5 products were taken from Google Earth Engine's daily collections, which use UTC days and, for ERA5, end in
  July 2020. IMD's rain day ends at 08:30 IST, so ERA5 is shifted by one day for rain.
- One random seed per network. The first network's size and settings were fixed in advance. The one for left-out places
  is the best of four tried, after the test years had already shown that the first one failed there.
