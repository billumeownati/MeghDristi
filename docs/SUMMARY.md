# MeghDristi: project summary

**One line.** A live forecasting and extreme-weather risk map for India that corrects ECMWF forecasts with machine
learning, updates itself daily, and publishes how often it is right and wrong.

[Live site](https://meghdristi.debz.in) · [Results](https://meghdristi.debz.in/research) · [README](../README.md)

## The problem

Global forecast models see India on a coarse grid. Against IMD's observations the raw ECMWF forecast runs about
0.8 °C too cold by day and 0.7 °C too warm by night, with larger errors along the coast, in the Western Ghats and in
the northeast. Most of India has no local forecast history to correct this with.

## What I built

- **A data pipeline** over 75 years of IMD daily rain and temperature, past ECMWF forecasts, and terrain and land
  cover from Google Earth Engine, with quality checks and a recorded source for every file.
- **A forecast correction model** (LightGBM quantile regression, conformally calibrated) that uses the land to work at
  places it has no history for.
- **A daily job** that fetches the newest forecast, corrects it, derives risk levels, loads a Postgres database and
  then scores earlier forecasts against observations.
- **A public website** with a map, place search, a seven-day forecast with uncertainty, risk levels and a research
  page, usable on phones, in light and dark.
- **Climate analysis**: trends in extreme rain 1951–2025, monsoon rainfall regions, and the El Niño and Indian Ocean
  links, humid heat since 1980, and a climate explorer that maps the trend in every grid cell.
- **A downscaling study** for Northeast India and West Bengal, from 0.25° to 0.1° for temperature and against IMD for
  rain, comparing interpolation, lapse rates, LightGBM and a U-Net, including where the learned models fail.

## Resume bullets

Every number below is in `reports/`.

- Built and deployed an end-to-end geospatial ML platform for India (Python, LightGBM, Next.js, Postgres/PostGIS,
  GitHub Actions) that publishes 7-day forecasts for 4,964 grid cells every day on free-tier infrastructure.
- Cut ECMWF's three-day forecast error (RMSE) by 25% for maximum and 28% for minimum temperature at places unseen in
  training, using terrain-aware LightGBM post-processing; gains significant by the Diebold–Mariano test (p < 0.003).
- Calibrated forecast uncertainty with conformal prediction, raising the coverage of the 80% interval for maximum
  temperature from 67–72% to 77–80%.
- Added heat-wave, cold-wave and heavy-rain risk levels on IMD's criteria; on held-out months caught 65% of cold-wave
  events a day ahead against 15% for the raw forecast.
- Analysed 75 years of rainfall with autocorrelation-corrected trend tests and false-discovery control, and tested the
  "weakening El Niño–monsoon link" against what chance alone would produce.
- Built a PyTorch U-Net for downscaling that cut temperature error 12–16% below LightGBM where past data exists; found
  with a leave-region-out test that it failed at unseen places, and fixed it to beat LightGBM there by 6–12%.

## Questions an interviewer may ask

| Question | Short answer |
|---|---|
| Why compare with bias-corrected ECMWF as well as raw? | Much of the raw error is a near-constant offset between grids. Removing it is easy, so it is the fair bar. |
| How did you avoid leakage? | Rolling-origin tests with a 7-day gap; observations only up to the day before issue; whole 10° blocks held out for the unseen-place test. |
| Did extreme rain increase? | The IMD grid says so for central India, and it is widely quoted. I found the whole rise is a step in the 1970s with no trend since, ERA5-Land does not show it, and a published study traces such a jump to the changing gauge network. So I report it as unconfirmed. |
| Where does it lose? | For a place with its own long record, simple bias correction beats it on minimum temperature. Rain: the expected amount puts light rain on too many days and rarely reaches very heavy totals. |
| Why show the mean for rain but the median for temperature? | Daily rain is mostly zero with a long tail, so the median ran 1.4 to 2.4 mm a day below the observed average. The mean model was picked on training data (against median and Tweedie), then confirmed on later months. It costs some average-error (MAE) to gain on bias and RMSE. |
| Why LightGBM and not deep learning? | For the daily forecast, 18 months at 100 places is small; trees do well there and are cheap to run. For downscaling, with 14 years of full maps, I did build a U-Net. |
| Did the U-Net beat LightGBM? | Where past data exists, clearly: 12–16% lower temperature error. On places it never saw, my first network was 30–71% worse: it got the terrain pattern right but not the overall level. Removing position from its inputs and, above all, training it on random patches (chosen on the tuning years) made it 6–12% better than LightGBM there. The gain is in the hills; on the low plains LightGBM is still a little better. |
| What would you do next? | A better rain model, more forecast history, ensemble inputs, and several random seeds for the networks. |

## Not done yet

The other analyses that need ERA5.
