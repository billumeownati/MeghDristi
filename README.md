# MeghDristi (मेघदृष्टि)

Seven-day weather forecasts and extreme-weather risk for India, on a public map that updates itself every morning.
A machine-learning model corrects the ECMWF forecast using India Meteorological Department (IMD) observations and the
shape of the land.

**Live:** [meghdristi.debz.in](https://meghdristi.debz.in) · **Method and results:**
[meghdristi.debz.in/research](https://meghdristi.debz.in/research)

> A research project, not an official warning service. For warnings, see IMD.

![Forecast map of India](docs/images/map.jpg)

## Headline results

All against IMD observations. Each table says which data the models had not seen.

**1. Places the model was never trained on** (each test place's whole 10° × 10° block left out; August 2024 to July
2025; error three days ahead):

| | Maximum temperature | Minimum temperature | Rain |
|---|---|---|---|
| RMSE lower than raw ECMWF by | 25% | 28% | 9% |

**2. Months after the training data** (average error one day ahead, MeghDristi / raw ECMWF, 100 places):

| Period | Maximum temperature, °C | Minimum temperature, °C | Rain, mm/day |
|---|---|---|---|
| August to December 2025 | **0.94** / 1.76 | **0.88** / 1.32 | **4.20** / 4.43 |
| January to July 2026 | **1.21** / 1.85 | **1.01** / 1.45 | **3.01** / 3.18 |

Rain is shown as the expected (average) amount. That was chosen over the median on the training period, then checked
on these months: the median's dry bias of 1.4 to 2.4 mm a day is gone, and on big misses (RMSE) it is 7 to 9% better
than raw ECMWF one day ahead.

**3. Uncertainty.** After conformal calibration the 80% temperature bands held 77–80% of observations in the
evaluation year.

**4. Cold waves.** One day ahead the risk level caught 65% of events with 43% false alarms, against 15% and 49% for raw
ECMWF (held-out months).

**5. Downscaling (Northeast India and West Bengal, research only).** Where past data exists, a U-Net brings ERA5
temperature 12–16% closer to the finer ERA5-Land than LightGBM does, and for rain it is 9% better than ERA5 against IMD
while keeping heavy rain. At places left out of training my first network failed on temperature (30–71% worse than
LightGBM); without latitude and longitude and trained on random patches it is 6–12% better, with the gain in the hills
and not on the plains. ERA5-Land is a model's output, not a measurement ([details](reports/downscaling_notes.md)).

**6. Climate.** Across lowland India the warm-season wet-bulb temperature, a measure of humid heat, rose 0.11 °C a decade
from 1980 to 2025 (ERA5-Land). The widely reported rise in central India's very heavy rain appears in IMD's gauge grid only
as a step in the 1970s, with no trend since 1981, and ERA5-Land does not show it, so it is
[not safe to quote](reports/climate_notes.md). El Niño and the Indian Ocean Dipole together explain about 35% of the year-to-year swing in
monsoon rain, and these data do not show a lasting weakening of the El Niño link.

### Where it falls short

- Rain is hard. The expected amount spreads rain over too many days (2.5 mm or more is forecast 1.6 to 2 times as often
  as it happens) and very heavy rain (64.5 mm) far too rarely. Its average miss is also larger than the median's.
- On later months the temperature bands drifted: 82–90% for maximum (too wide), 71–75% for minimum (too narrow).
- Heat-wave and heavy-rain levels miss more than half of events.
- No MeghDristi temperature above 1,000 m: the observation grid is too smooth there to train on or to judge by.
- The forecast history behind the training is short (18 months, 100 places), and ensemble spread is not used.

Full tables and caveats: [reports/](reports/).

## What is on the site

| Forecast for a place, with its 80% band | Risk levels on a phone |
|---|---|
| ![Place forecast panel](docs/images/place.jpg) | <img src="docs/images/phone-risk.jpg" alt="Cold wave risk on a phone" width="260"> |

- Maximum and minimum temperature, rain, humidity, wind and pressure for today and seven days ahead, on 4,964 cells of
  a 0.25° grid. The first three are corrected by the model; the rest are raw ECMWF.
- Heat-wave, cold-wave and heavy-rain risk, using IMD's thresholds.
- Search for a town, district or state, or use your location. Links can be shared.
- A page for every district with its seven days and any risk in it.
- A research page with the skill, calibration, trend and monsoon results.
- A climate explorer: the trend in rainfall, temperature and humid heat for every grid cell, with the all-India series.

## How it works

```mermaid
flowchart LR
    subgraph history[Built once]
        IMD[IMD daily rain and temperature<br/>1951-2025] --> CUBE[0.25° cube<br/>quality checks]
        GEE[Terrain and land cover<br/>Google Earth Engine]
        ARCH[Past ECMWF forecasts<br/>Open-Meteo] --> FIT[LightGBM quantile models<br/>+ conformal calibration<br/>+ expected rainfall]
        CUBE --> FIT
        GEE --> FIT
    end
    subgraph daily[Every day at 05:00 IST, GitHub Actions]
        LIVE[Latest ECMWF forecast] --> POST[Correct, add risk levels]
        POST --> DB[(Neon Postgres<br/>+ PostGIS)]
        DB --> VER[Score past forecasts<br/>against IMD]
        VER --> DB
    end
    FIT --> POST
    DB --> WEB[Next.js on Vercel<br/>MapLibre map]
```

| Layer | Tools |
|---|---|
| Data and features | Python 3.12, xarray, Zarr, pandas, GeoPandas, Google Earth Engine |
| Statistics | Hamed–Rao Mann–Kendall with false-discovery control, extreme-value fits, EOFs, k-means, block bootstrap, Diebold–Mariano |
| Models | LightGBM quantile regression, ridge and climatology baselines, conformal calibration, a PyTorch U-Net for downscaling |
| Website | Next.js, React, TypeScript, Tailwind, MapLibre GL, Neon Postgres, Vercel |
| Operations | GitHub Actions (tests and the daily forecast), uv, Ruff, pytest |

The whole thing runs on free tiers.

## Run it

```powershell
uv sync --extra geo --extra stats --extra ml --extra db
```

```powershell
uv run pytest -m "not network"
```

The website starts with placeholder data when `DATABASE_URL` is not set:

```powershell
cd web; npx -y pnpm@10 install; npx -y pnpm@10 dev
```

Rebuilding from raw data needs free accounts for Copernicus CDS and Google Earth Engine, and several hours of
downloads. The order:

| Step | Command (`uv run meghdristi …`) |
|---|---|
| Observations and indices | `data imd rain` (and `tmax`, `tmin`), `data indices` |
| Land and places | `data boundaries`, `data static-features`, `data cube`, `data gazetteer` |
| Past forecasts | `data locations`, `data openmeteo` |
| Analysis | `qc imd`, `eda imd`, `eda trends`, `eda monsoon` |
| Humid heat and rain cross-check | `data heat-fields`, `eda climate` |
| Downscaling study | `data downscale-fields`, `models unet`, `models unet-unseen` (need a GPU; `uv sync` with `--extra dl`), `models downscale` |
| Models and evaluation | `models baselines`, `models quantiles`, `models explain`, `models risk-backtest`, `models verify-recent`, `models train-operational`, `models retrain`, `models compare-candidate` |
| Database and daily job | `db migrate`, `db seed`, `pipeline forecast --publish`, `pipeline verify` |

Every downloaded file is recorded in `data/catalog.yaml` with its source, licence, date and checksum. Data is not
committed.

## Repository

| Path | Contents |
|---|---|
| `src/meghdristi/` | Data collection, statistics, models, pipeline and database code |
| `web/` | The website and its API routes |
| `models/operational/` | The models the daily job uses |
| `reports/` | Results, each with a notes file that reads them |
| `tests/` | Python tests |
| `docs/` | [Project summary](docs/SUMMARY.md), [plan](docs/BLUEPRINT.md), [database](docs/DATABASE.md), [data cubes](docs/DATA_CUBES.md), [daily pipeline](docs/PIPELINE.md) |

## Data and credit

- IMD gridded rainfall and temperature (India Meteorological Department, Pune).
- ECMWF forecasts through [Open-Meteo](https://open-meteo.com) (CC BY 4.0, non-commercial use).
- Niño-3.4 and Dipole Mode Index from NOAA PSL.
- Terrain and land cover from public Google Earth Engine datasets.
- State and district boundaries: Survey of India, through the
  [National Water Data Portal](https://nwdp.nwic.gov.in/dataset/district-boundary).
- Place names from [GeoNames](https://www.geonames.org) (CC BY 4.0).

## Licence

The code is under the [MIT licence](LICENSE). The licence does **not** cover the data: the sources above keep their own
terms, including for the model files in `models/operational/` and the results in `reports/`, which are derived from
them. Open-Meteo's free tier is for non-commercial use.
