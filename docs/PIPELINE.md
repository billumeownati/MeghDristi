# Daily forecast pipeline

`meghdristi pipeline forecast` (GitHub Actions workflow `forecast.yml`, about 05:00 IST) does four things:

1. **Fetch** today's ECMWF IFS 0.25° forecast for every one of the 4,964 grid cells from Open-Meteo
   (`src/meghdristi/data/openmeteo_live.py`). Same model and the same hourly-to-daily rules as the training archive.
   One call per cell: about 5,000 of the free 10,000 a day. Limits seen: 600 a minute and **5,000 an hour**, so a run
   (4,964 cells) fits in one hour only if nothing else called the API in that hour; otherwise the job waits for the
   window to reset and carries on (it never publishes a partial fetch). The pull of the training archive shares this
   quota, so do not run both at once. Typical run time 10 to 15 minutes.
2. **Post-process** with the bundle in `models/operational/` (`src/meghdristi/models/operational.py`): P10, P50, P90 of
   max temperature, min temperature and rain for leads 1-7, plus `ml_mean`, the expected rainfall, which is what the rain
   map and place panel show (the band is still P10-P90, and risk levels still use the quantiles). Rh, wind and pressure
   are raw ECMWF only.
3. **Check**: every layer must have at least 90% of cells and the quantiles must not cross, otherwise nothing is
   published.
4. **Publish** one `forecast_issues` row plus its `forecast_grids` in a single transaction, make it `live`, retire the
   previous one and prune issues older than 90 days. The website picks it up through the `latest_issue` view; the
   placeholder issue is never shown again once a real one exists.

## Run it

```powershell
uv run --no-sync meghdristi pipeline forecast               # dry run: saves data/interim/forecast/*.npz only
uv run --no-sync meghdristi pipeline forecast --publish     # also writes to the database
uv run --no-sync meghdristi pipeline forecast --reuse data/interim/forecast/raw_2026-12-21.npz --publish
```

`--reuse` publishes a saved fetch without spending quota again. Retrain the bundle with
`meghdristi models train-operational` (needs the IMD cube and the Open-Meteo archive; the bundle is committed so the
daily job needs neither).

## To switch it on (your steps)

1. GitHub repository, Settings, Secrets and variables, Actions: add the secret `DATABASE_URL` (a connection string
   that can write, e.g. the owner login's pooled URL) and the variable `FORECAST_ENABLED` = `true`.
2. Run the workflow once by hand ("Run workflow") and check the site.

## Expected rainfall

`src/meghdristi/models/rain_amount.py`, saved as `models/operational/rain_amount.json.gz`. The method was chosen with
`meghdristi models rain-method` (`reports/rain_selection.csv`): each block of training months predicted by models that
did not see it, days 1, 3 and 5 averaged.

| Rain forecast | bias, mm | MAE | RMSE |
|---|---|---|---|
| Median (what was shown before) | -2.13 | 3.34 | 11.30 |
| **Mean (squared error)** | +0.01 | 3.97 | 10.51 |
| Tweedie | -0.45 | 3.73 | 10.55 |
| Raw ECMWF | +0.26 | 4.24 | 11.85 |

`train-operational` refits it with the quantile models; `train-rain-amount` refits it alone on the shipped models' days.
The database needs migration `0004_rain_expected.sql` (`meghdristi db migrate`) **before** code that publishes
`ml_mean` runs, or the publish is refused and the previous forecast stays live.

## Risk layers

For leads 1-7 the job also writes `risk_heat` (on tmax), `risk_cold` (on tmin) and `risk_rain` (on rain): level 0-3 per cell
from the three quantiles and IMD's criteria (`src/meghdristi/risk.py`). `meghdristi models risk-backtest` scores them on
held-out months (`reports/risk.md`).

## Checking against observations

After publishing, the job runs `meghdristi pipeline verify --save`. For every stored issue (kept 90 days), each day
that has passed is compared with IMD's near-real-time grids, and one row per day, variable and lead goes into the
`verification` table for MeghDristi and for raw ECMWF (`model_version = 'ecmwf_raw'`): number of cells, RMSE, bias
and, for MeghDristi, how often the 80% band held. The step may fail without failing the job (IMD's server may be
unreachable from the runner); unscored days are picked up on a later run. Without `--save` it only prints.

`meghdristi models verify-recent` is the same question asked of the months after the training data, from the forecast
archive (`reports/verification.md`).

## Known differences between training and running

- No observation input at run time (IMD arrives days late); the research models used the newest observed anomaly.
- Run-time lead 1 is the forecast for tomorrow from the 12 UTC run of the day before the issue (the job runs at
  about 05:00 IST); the archive's `previous_dayN` series uses runs issued exactly N days before each hour, so run-time
  forecasts are typically somewhat older (up to about half a day) than their training counterparts.
- Trained on about 100 locations and 18 months of NWP; applied everywhere. See `reports/quantiles.md` (unseen
  locations) for what that costs.
- Open-Meteo is a free, non-commercial service (CC BY 4.0); keep the credit on the site.
