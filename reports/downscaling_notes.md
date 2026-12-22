# Reading the downscaling results

Tables: [downscaling.md](downscaling.md). Code: `src/meghdristi/models/downscale.py` (baselines and LightGBM) and
`unet.py` (the network). Run: `meghdristi data downscale-fields`, `meghdristi models unet`, then
`meghdristi models downscale`.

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

## Where the past is not known, the U-Net fails for temperature

- Maximum-temperature RMSE is 2.15 degC, 71% worse than LightGBM (1.26) and worse even than plain interpolation
  (2.02). Minimum temperature is 30% worse (1.55 against 1.20).
- It gets the fine pattern better than LightGBM (correlation 0.86 against 0.67) but not the overall level. Much of
  ERA5's warm bias remains (+1.13 degC for maximum), visible as round hot patches in `downscaling_maps.png`.
- The likely reason, **not tested**: the network is given latitude and longitude, so it can tie its correction to a
  location, and nothing in training constrains what it does inside a block that is never scored. Trying it without
  those inputs is the next experiment. It should be chosen on the tuning years, not on these test scores.
- For rain the U-Net is only 1% better than LightGBM at places left out, and both miss almost all heavy rain there.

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
- One random seed per network, and the network's size and settings were fixed in advance, not tuned.
