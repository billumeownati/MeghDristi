# MeghDristi — Technical Blueprint & 30-Day Roadmap

> **MeghDristi** (मेघदृष्टि, "cloud-sight"): a reproducible geospatial ML platform for India that analyses 40+ years of
> weather, satellite and terrain data, forecasts six weather variables plus extreme-weather risk, downscales
> rainfall/temperature over complex terrain, and serves everything through a public, auto-updating map website.

| | |
|---|---|
| **Scope** | All India at 0.25° (~25 km) + one high-resolution deep-dive region: **Northeast India + West Bengal** (decided 2026-12-20) |
| **Timeline** | 30 days, solo |
| **Compute** | Laptop (RTX 3050 4 GB, 16 GB RAM) for data, EDA and tree models; Kaggle/Colab free GPUs for deep learning |
| **Hosting** | Free tiers: Next.js website on **Vercel** at **meghdristi.debz.in**, FastAPI ML service on **Render** at api.meghdristi.debz.in, **Neon** Postgres + PostGIS, GitHub Actions for the daily pipeline, GitHub Releases as the archive |
| **Status** | Plan only. No code yet. Items marked **[verify]** were not confirmed from primary sources during research |

---

## 0. TL;DR: what makes this a flagship project

Most "weather prediction" portfolio projects train one model on one city's CSV and report an R². MeghDristi is
designed to stand apart on five points recruiters and reviewers look for:

1. **Real scientific questions, with hypothesis tests.** It replicates and extends a *Nature Communications* finding
   (Roxy et al. 2017, threefold rise in extreme rain over central India) with data up to 2025, and tests whether the
   ENSO–monsoon link is weakening.
2. **Honest benchmarking.** Every model is compared with climatology, persistence **and a real operational forecast
   (ECMWF IFS/AIFS)**, using proper scoring rules and Diebold–Mariano significance tests. No random-split leakage.
3. **Geospatial depth.** Terrain-aware features (windward exposure, roughness, lapse-rate physics), spatial
   cross-validation, geographically weighted regression, deep-learning downscaling, and triple-collocation analysis of
   which rainfall dataset to trust where.
4. **Explainability grounded in physics.** For example, "did the model learn the ~6.5 °C/km lapse rate?", answered with
   SHAP dependence on elevation and checked against atmospheric physics.
5. **A live product.** A proper website with an interactive map of India: a daily GitHub Actions job fetches the
   latest ECMWF forecast, applies MeghDristi's ML correction to every 25 km cell, publishes 7-day forecasts with
   uncertainty, and **verifies itself** against observations once they come in.

---

## 1. Research questions

Each question has a hypothesis, a method and a measurable output. RQ1–RQ4 are the core; RQ5–RQ6 are stretch.

| # | Research question | Hypothesis (H₁) | Method | Deliverable |
|---|---|---|---|---|
| **RQ1** | Are extreme-rainfall days and humid-heat days becoming more frequent in India, and where? | Frequency of days ≥ 150 mm (central India) and of wet-bulb ≥ 28 °C days has a positive monotonic trend 1951–2025 | Modified Mann–Kendall (Hamed–Rao, autocorrelation-corrected) + Sen's slope per grid cell; **field significance with FDR** (Wilks 2016); Pettitt change-point; GEV return levels for 1951–1990 vs 1991–2025 | Trend maps with significance stippling; replication table vs Roxy et al. 2017 |
| **RQ2** | How much interannual monsoon (JJAS) rainfall variance do ENSO and IOD explain, by region, and is the ENSO link weakening? | ENSO–rainfall correlation has weakened since ~1980 (Kumar et al. 1999), IOD partly compensates | Partial correlations, 21-year rolling correlations with bootstrap CIs, EOF/PCA of rainfall anomalies; stretch: PCMCI causal discovery (tigramite) | Correlation maps, rolling-correlation plot, variance-explained table |
| **RQ3** | Can a geo-aware ML model add skill to an operational NWP forecast for 1–7 day Tmax, Tmin, rain, RH, wind and MSLP across India? | ML post-processing (MOS) reduces RMSE vs raw ECMWF output, especially in complex terrain and coastal zones | LightGBM/TFT post-processing with terrain and land-surface features; skill scores vs raw NWP, persistence, climatology; DM test; stratified by region, season and elevation | Skill scorecard; "where does ML help most" map |
| **RQ4** | Can terrain-aware ML downscale and bias-correct coarse reanalysis rainfall and temperature over Northeast India and West Bengal? | U-Net with DEM channels beats bilinear interpolation and quantile mapping (BCSD), especially for extremes (R95p) | ERA5 0.25° → IMD 0.25° rain (bias correction) and → ERA5-Land 0.1° temperature (downscaling); leave-region-out CV | Before/after maps, extreme-quantile skill, power spectra |
| RQ5 (stretch) | Which rainfall product (IMD gauge, IMERG satellite, ERA5 reanalysis) is most reliable, and where? | Satellite errors grow over orography and coasts; reanalysis errors grow in convective regimes | **Triple collocation** (error variances without ground truth) | Error-variance maps per product |
| RQ6 (stretch) | How much predictive value do geospatial features add? | Static terrain + land-cover features reduce RMSE most in hilly and coastal cells | Grouped-feature ablation + grouped permutation importance | Ablation table and map |

---

## 2. Data sources

### 2.1 Core (needed for the MVP)

| Dataset | What | Resolution / span | Access | Notes |
|---|---|---|---|---|
| **IMD gridded rainfall** (Pai et al. 2014) | Gauge-based daily rainfall, India land only | 0.25°, 1901–2025 | `imdlib` (Python), also Google Earth Engine `IMD/RAINFALL` | **Ground truth for rainfall.** GEE catalog lists data to late Dec 2025 |
| **IMD gridded temperature** (Srivastava et al. 2009) | Daily Tmax / Tmin | 1°, 1951– | `imdlib` | Coarse. Station network shrinks to ~180 stations after 2008, so **trend artefacts are possible** and must be checked |
| **ERA5** (ECMWF reanalysis) | t2m max/min/mean, d2m, u10/v10, msl, sp, tp, tcwv, swvl1, CAPE; 850 hPa u/v/q | 0.25°, 1940– (daily aggregates) | CDS API (`derived-era5-single-levels-daily-statistics`), or Google's ARCO-ERA5 Zarr on GCS **[verify path]** to avoid CDS queues | Consistent truth for all six variables. CC-BY licence |
| **ERA5-Land** | t2m, d2m, soil moisture, tp | 0.1°, 1950– | CDS (`reanalysis-era5-land`) | Downscaling target for temperature (RQ4). Split requests by month to avoid "request too large" errors |
| **Open-Meteo** | (a) ERA5 point time series; (b) **Previous Runs API**: archived ECMWF IFS / GFS / AIFS forecasts at fixed lead times | Point queries; ECMWF IFS previous runs from **3 Feb 2024** (leads 1–7 complete from 10 Feb 2024) | Free, no key, CC-BY 4.0, non-commercial fair use | Gives the **real NWP baseline and training pairs** for RQ3 at the ~500 training locations. Batch many coordinates per call |
| **ECMWF open data** (IFS 0.25° + AIFS) | Live gridded forecasts, 4 runs/day, to 15 days | 0.25° | `ecmwf-opendata` Python client (ECMWF portal or AWS/Azure/GCP mirrors), CC-BY 4.0 | **Live input for the website.** Gridded, so the ML correction can run on every Indian cell, with no API rate limits. The ECMWF portal keeps only ~4 days, the cloud mirrors much longer |
| **Copernicus DEM GLO-30** | Elevation | 30 m | GEE `COPERNICUS/DEM/GLO30_2024_1` (the older `GLO30` asset is deprecated) | Aggregate to grid: mean, std (roughness), slope, aspect, TPI. Attribution required |
| **ESA WorldCover / MODIS MCD12Q1** | Land cover | 10 m / 500 m | GEE | Fractions per cell (urban, cropland, forest, water) |
| **Climate indices** | Niño-3.4 / ONI, DMI (IOD) | Monthly, 1870– | NOAA PSL / CPC text files | For RQ2 and as slow covariates |

### 2.2 Satellite and enrichment (Week 2, as time permits)

| Dataset | Use | Access |
|---|---|---|
| **GPM IMERG V07 Final** | Satellite rainfall 0.1°, 2000–; RQ5 and downscaling feature | GEE `NASA/GPM_L3_IMERG_V07` (half-hourly, aggregate to daily), or UCAR RDA daily NetCDF. "Permanent" V07 only to 2025-09-30 because of the V08 transition |
| **MODIS LST (MOD11A2) + NDVI (MOD13A2)** | Land-surface temperature and vegetation climatologies as features; urban heat island analysis | GEE |
| **GHSL built-up surface** | Urban fraction for UHI effects on Tmin | GEE |
| **Station observations** (GHCN-Daily, NOAA ISD via Meteostat) | Independent point verification (gridded data is not truth at a point) | `meteostat` Python / NOAA FTP. Check the India inventory first: expect a few hundred stations with gaps |
| **IBTrACS** (stretch) | Cyclone tracks for coastal risk | NOAA NCEI |
| **INSAT-3D/3DR** (stretch, likely out of scope) | Indian geostationary imagery (IR cloud-top, HEM rain) | MOSDAC: needs registration and approval, 5,000 files/day limit. Start registration on Day 1 if you want it |

### 2.3 Accounts to create on Day 1 (only you can do these)

- **Copernicus CDS** account + accept the ERA5 and ERA5-Land licences + `~/.cdsapirc`
- **Google Earth Engine**: a Cloud project registered for noncommercial use (Community tier: 150 EECU-hours/month, enough here)
- **NASA Earthdata** (only if downloading IMERG outside GEE)
- **Kaggle** (phone-verified for GPU), **GitHub** (code, daily pipeline, archive)
- **Vercel** (Hobby), **Render** (free), **Neon** (free); sign in to all three with GitHub
- DNS access for **debz.in** (records for `meghdristi` and `api.meghdristi`)
- Optional: **MOSDAC** (INSAT), **Hugging Face** (datasets hosting)

### 2.4 Licences and terms to respect

ERA5 and Copernicus: CC-BY, attribution. Open-Meteo: CC-BY 4.0, free for non-commercial use. Meteostat: no commercial
redistribution as-is. IMD gridded data: research use, check terms before redistributing raw files (publish derived
products and code, not IMD binaries). GEE: noncommercial. Copernicus DEM: the "© DLR e.V." notice when modified.

---

## 3. System architecture

```mermaid
flowchart LR
  subgraph Sources
    A1[IMD rain/temp]:::s
    A2[ERA5 / ERA5-Land]:::s
    A3[Open-Meteo NWP archive + live]:::s
    A4[GEE: DEM, land cover, MODIS, IMERG]:::s
    A5[ENSO / IOD indices]:::s
  end
  subgraph Lake["Data lake (local + Kaggle dataset)"]
    B1[raw/ immutable downloads]
    B2[interim/ QC'd Zarr cubes]
    B3[features/ GeoParquet tables]
  end
  subgraph ML
    C1[EDA + statistics notebooks]
    C2[Feature pipeline]
    C3[Models: baselines, LightGBM, GWR, TFT, U-Net]
    C4[Evaluation + XAI]
    C5[MLflow tracking + Optuna]
  end
  subgraph Serving["Serving (free tiers)"]
    D0[ECMWF open data: live IFS/AIFS]:::s
    D1[GitHub Actions daily cron]
    D2[(Neon Postgres + PostGIS)]
    D3[meghdristi.debz.in: Next.js on Vercel]
    D4[api.meghdristi.debz.in: FastAPI on Render]
    D5[GitHub Releases: archive + model artifacts]
  end
  Sources --> B1 --> B2 --> B3 --> C2 --> C3 --> C4
  C3 <--> C5
  C1 --- B2
  D0 --> D1
  C3 -->|model artifacts| D5
  D1 --> D2
  D1 --> D5
  C4 -->|analysis layers| D2
  D2 --> D3
  D2 --> D4
  D5 -->|models| D4
  classDef s fill:#eef
```

### 3.1 Storage formats

- **Gridded data:** `xarray` + **Zarr** (chunked by time, compressed). ERA5 daily for the India box (≈125 × 119 cells,
  1981–2025) is about 1 GB per variable as float32 before compression, roughly 10 GB for the core set. That fits on D:.
- **Tabular data:** **GeoParquet**, queried with **DuckDB** (fast, out-of-core, no server).
- **Static layers:** Cloud-Optimized GeoTIFF (COG) for terrain and land-cover rasters.
- **Never commit data to git.** Publish the curated, derived data cube as a **Kaggle Dataset** (visibility, plus it is
  how the GPU notebooks read it) and archive a release on **Zenodo** for a DOI.

### 3.2 Grids and the "unit of modelling"

| Track | Unit | Size | Why |
|---|---|---|---|
| Statistics (RQ1–2, RQ5) | All IMD land cells at 0.25° (~4–5k cells) | 1951–2025 | Full spatial coverage for trend maps |
| Forecasting (RQ3) | ~500 **locations**: stratified sample of grid cells by subdivision × elevation band × coast distance, plus district HQs and station sites | 500 × 35 y × 365 d ≈ 6.4 M rows | A table this size fits LightGBM in 16 GB RAM. The trained model is then applied to **every** 0.25° cell for the website; spatial CV is what justifies applying it to cells it never saw |
| Downscaling (RQ4) | Northeast India + West Bengal box (≈ 21.5–29.5 °N, 85.8–97.5 °E) as image patches | 0.25° → 0.1° | Fits a small U-Net on a Kaggle T4 |

---

## 4. Data science lifecycle

### 4.1 Collection (Week 1)

- One script per source in `src/meghdristi/data/`, idempotent (skip files already downloaded), logging and retries.
- `make data` rebuilds everything from scratch, and a `data/catalog.yaml` records the source URL, version, licence,
  download date and checksum of every file.
- **Start CDS requests on Day 1.** CDS queues can take hours, so run them in the background while you do the rest.

### 4.2 Cleaning and quality control

- Unit harmonisation (K → °C, m → mm, accumulations → daily totals, ERA5 day boundary in UTC vs IST: a 5.5 h shift
  matters for daily rain and Tmax).
- Regrid everything to the IMD 0.25° grid with **conservative regridding** for rain (xESMF) and bilinear for state
  variables. Document the choice.
- Missing data: IMD fill values (−999), station gaps. Report gap statistics and never interpolate the targets.
- Physical-consistency checks: Tmin ≤ Tmean ≤ Tmax, RH ∈ [0, 100], rain ≥ 0, d2m ≤ t2m.
- Outliers: robust z-score of anomalies against the day-of-year climatology, flag rather than drop. Cross-check
  suspicious extremes against news events (e.g. Kerala, Aug 2018).
- **Homogeneity:** test the IMD temperature series for breaks around 2008 (station network change) with Pettitt /
  SNHT. If present, restrict temperature trend analysis or use ERA5 for it. This kind of caveat is what separates
  rigorous work from naive work.
- Output: an automated **data quality report** (HTML) per source.

### 4.3 Exploratory data analysis (Week 1–2)

- Climatologies: annual cycle by subdivision, JJAS rainfall maps, Tmax seasonality, wet-bulb maps.
- Distributions: rainfall is zero-inflated and heavy-tailed, so look at wet-day frequency and intensity separately.
  Gamma / mixed fits.
- **EOF/PCA** of monsoon rainfall anomalies: the leading modes (e.g. the north–south "active/break" dipole).
- **Regionalisation:** cluster cells into homogeneous rainfall regions (k-means / HDBSCAN on climatology + EOF
  loadings), and compare with IMD's 36 meteorological subdivisions.
- **Spatial autocorrelation:** Moran's I and semivariograms of rainfall and temperature anomalies. The
  autocorrelation range sets the **block size for spatial CV** (Roberts et al. 2017).
- Temporal autocorrelation: ACF/PACF, which sets lag features and the block-bootstrap length.
- Dataset intercomparison: IMD vs ERA5 vs IMERG bias maps, especially over Northeast India, West Bengal and the Western Ghats.
- Case studies: Assam/Meghalaya floods (June 2022) and Cyclone Remal over West Bengal (May 2024) for the deep dive; Kerala floods (Aug 2018), the 2024 north India heatwave.

### 4.4 Statistical analysis and hypothesis testing

| Test | Used for | Library |
|---|---|---|
| Modified Mann–Kendall (Hamed–Rao) + Sen's slope | Trends with autocorrelation (RQ1) | `pymannkendall` |
| Benjamini–Hochberg FDR at α_FDR = 0.1 | Field significance across thousands of cells | `statsmodels` |
| Pettitt / SNHT | Change points and inhomogeneity | `pyhomogeneity` |
| GEV fit + likelihood-ratio test | Have return levels changed? (RQ1) | `scipy.stats`, `pyextremes` |
| Partial correlation, bootstrap CIs | ENSO/IOD vs monsoon (RQ2) | `pingouin`, custom |
| **Diebold–Mariano** (HAC, Harvey correction) | Is model A significantly better than model B? (RQ3) | custom / `statsmodels` |
| Moving-block bootstrap | CIs on every reported metric | custom |
| Wilcoxon signed-rank | Paired error comparisons by region | `scipy` |
| Triple collocation | Product error variances without truth (RQ5) | custom (≈50 lines) |

### 4.5 Geospatial feature engineering

**Static (per cell / location)**

- Elevation (mean, max, std = roughness), slope, aspect (as sin/cos), Topographic Position Index (cell vs 5 km and 25 km
  neighbourhoods), **height above the coastal plain**.
- **Orographic exposure index:** slope component facing the climatological monsoon wind, `∇z · û_JJAS`. This is a
  physically motivated feature for windward vs leeward rain, which suits the Meghalaya plateau and Himalayan-foothill deep-dive.
- Distance to coast, distance to the nearest major water body, continentality.
- Land-cover fractions (urban, cropland, forest, water), NDVI climatology, MODIS LST climatology, urban fraction (GHSL).
- Location: avoid raw lat/lon as the only spatial signal (it encourages memorising). Use it together with the physical
  features, and test generalisation with spatial CV.

**Dynamic (per day)**

- Lags (1, 2, 3, 7 days) and rolling stats (3, 7, 30 days) of every variable. Rolling **antecedent rainfall** and soil moisture.
- **Standardised anomalies** relative to a 1991–2020 day-of-year climatology (smoothed with harmonics).
- Derived physics: RH and dew-point depression from d2m, **wet-bulb temperature** (Stull 2011 approximation, or
  psychrometric iteration with `metpy`), heat index, wind speed and direction, pressure tendency, moisture flux
  (q·u at 850 hPa).
- **Spatial lag features:** mean of neighbouring cells and **upwind** cells (using the day's 850 hPa wind).
- Calendar: day-of-year harmonics, monsoon phase (days since onset over Kerala).
- Slow climate drivers: Niño-3.4, DMI (monthly, lagged so they are known at forecast time).
- **NWP features** (RQ3): the ECMWF/GFS forecast of the target variable and neighbours at that lead time.

**Leakage rules (write them in the README and enforce them in tests):** every feature must be computable at the
forecast issue time. Climatologies are computed on the training years only. Normalisation statistics come from the
training fold only. NWP features use the forecast as issued, never the analysis.

### 4.6 Feature selection

1. Remove near-duplicates (|ρ| > 0.95) and check VIF for the linear baseline.
2. Mutual information ranking per target.
3. **Grouped permutation importance** on a spatially blocked validation fold (groups: lags, terrain, land surface,
   NWP, climate indices). Also gives RQ6's ablation.
4. SHAP-based recursive elimination for the final LightGBM, to keep models compact for the free-tier deployment.

### 4.7 Modelling

| Family | Model | Role | Where it runs |
|---|---|---|---|
| Baselines | Day-of-year climatology, persistence, damped persistence | Floor that every model must beat | Laptop |
| Baselines | **Raw NWP** (ECMWF IFS 0.25° / AIFS, via Open-Meteo) | The real-world bar for RQ3 | Laptop |
| Statistical | Ridge with harmonics; SARIMA/ETS on a few dozen sample locations | Interpretable reference, classic TS | Laptop |
| Spatial statistics | **Geographically Weighted Regression** (`mgwr`); regression kriging (RF + kriging of residuals) | Shows spatial non-stationarity; interpolation to stations | Laptop |
| Gradient boosting | **LightGBM global model** (one per target × lead, or lead as a feature); quantile objectives for P10/P50/P90; Tweedie or two-part (occurrence + amount) for rain | **Workhorse** for RQ3 and the deployed model | Laptop |
| Deep learning (time series) | **TFT** (Temporal Fusion Transformer) or **N-HiTS** via `neuralforecast`: global multi-location models | Tests whether deep sequence models beat boosting here | Kaggle T4 |
| Foundation model (cheap win) | **Chronos-Bolt / TimesFM** zero-shot | "Does a pretrained TS foundation model know weather?" baseline | Laptop CPU |
| Deep learning (spatial) | **U-Net** (≈ 2–8 M params) with DEM, exposure and land-cover channels | Downscaling / bias correction (RQ4) | Kaggle T4 |
| Classical downscaling | Bilinear, **quantile mapping / BCSD** (`xclim` / `ibicus`) | RQ4 baselines | Laptop |
| Extremes | Calibrated classifiers (LightGBM + isotonic) for heavy rain (≥ 64.5 mm, ≥ 115.6 mm, ≥ 204.5 mm: IMD categories) and **heatwave days** (IMD criteria: ≥ 40 °C plains / 37 °C coast / 30 °C hills and departure ≥ 4.5 °C from normal) and humid heat (Tw thresholds) | Risk layer | Laptop |
| Uncertainty | **Conformal prediction** (split/CQR, adaptive per season) on top of quantile models | Intervals with guaranteed coverage | Laptop |

**Out of scope by design (and say so in the write-up):** training a global ML weather model (GraphCast, Pangu, AIFS
class). Those need hundreds of GPU-days. MeghDristi *uses* ECMWF's AIFS/IFS output as an input and baseline, which is
the realistic industry pattern (ML post-processing). Diffusion downscaling (e.g. CorrDiff) is listed as future work.

### 4.8 Hyperparameter optimisation

- **Optuna** with TPE + median pruning; objective = mean CRPS (or RMSE) over **time-blocked** validation folds.
- Budget: ~50 trials per LightGBM target (minutes each on the laptop); ~15 trials for TFT/U-Net on Kaggle.
- Every trial logged to **MLflow** (local file store; copy the best runs' metadata into the repo as JSON).

### 4.9 Evaluation protocol

**Splits**

- Temporal: train 1981–2018 · validation 2019–2021 · **test 2022–2025 (touched once)**.
- NWP post-processing (only 2024+ NWP archive): rolling-origin CV by month blocks over Feb 2024 – Nov 2026 (~33 months), with a 7-day embargo
  between train and test.
- Spatial: **blocked CV** with blocks ≥ the residual autocorrelation range from the semivariogram, and
  **leave-region-out** (e.g. hold out all of the Northeast) for downscaling generalisation claims.

**Metrics**

| Target | Deterministic | Probabilistic / categorical | Spatial |
|---|---|---|---|
| Tmax, Tmin, RH, wind, MSLP | RMSE, MAE, bias, **MSE skill score** vs climatology & persistence, anomaly correlation (ACC) | CRPS, PIT histogram, interval coverage | Skill maps |
| Rainfall | RMSE on wet days, bias, KGE | **SEEPS** (ECMWF's rain score), CSI / ETS / frequency bias at IMD thresholds, Brier skill, reliability diagrams | **Fractions Skill Score**, power spectra (downscaling) |
| Extreme events | — | ROC-AUC, **PR-AUC** (rare events), Brier skill, reliability | Hit/miss maps for case studies |

Libraries: `scores` (Bureau of Meteorology's verification package), `xskillscore`, `properscoring`.

**Reporting rules:** every number comes with a block-bootstrap 95% CI. Model rankings come with DM tests. Results are
stratified by region, season (pre-monsoon, monsoon, post-monsoon, winter), elevation band and lead time. Report the
cases where ML *loses* to NWP too: that honesty is part of the value.

### 4.10 Explainable AI

- **TreeSHAP** for LightGBM: global importance, beeswarm, dependence plots.
- **Spatial SHAP maps:** map the mean |SHAP| of terrain features per cell to see where geography drives the prediction.
- **Physics sanity checks**
  - Lapse rate: the slope of SHAP(elevation) for Tmax should be ≈ −6.5 °C/km (environmental lapse rate). Report
    what the model learned.
  - Orographic rain: SHAP(exposure index) should be positive on the windward Meghalaya plateau and Himalayan foothills in JJAS.
  - Urban heat island: SHAP(urban fraction) on Tmin should be positive, strongest in pre-monsoon nights.
- **TFT attention** over lags (which past days matter at each lead).
- **U-Net:** integrated gradients / occlusion on DEM channels (stretch).
- Local explanations for the website's place panel: "why is the model forecasting 45 °C here tomorrow?"

---

## 5. The website (public deployment)

A real web application, not a notebook dashboard. Its centrepiece is a full-screen interactive map of India where you
can check everything: forecasts, risk, climate trends, model skill and data quality. Click anywhere to get a detailed
panel for that place.

### 5.1 Architecture: full-stack on free tiers

A proper three-tier web application: a server-rendered **Next.js** frontend, a **Python FastAPI** service for
ML-specific work and a public API, and a **Postgres + PostGIS** database, all on free tiers. The heavy ML (training,
daily inference on every cell, verification) still runs in GitHub Actions, so nothing user-facing waits on a
model run.

```mermaid
flowchart LR
  U[Browser] -->|pages, map data| V["meghdristi.debz.in<br/>Next.js on Vercel<br/>(SSR + route handlers, edge-cached)"]
  U -->|"explain, export, public API"| R["api.meghdristi.debz.in<br/>FastAPI on Render (Docker)"]
  V -->|SQL| N[("Neon Postgres + PostGIS")]
  R -->|SQL| N
  R -.->|loads| M[LightGBM models from GitHub Releases]
  G[GitHub Actions daily cron] -->|COPY forecasts, verification| N
  G -->|archive bundles, model artifacts| GR[GitHub Releases]
  G -->|revalidate webhook| V
```

| Tier | Choice | Free-tier facts that shaped the design |
|---|---|---|
| **Frontend** | **Next.js (App Router) + TypeScript on Vercel Hobby** at `meghdristi.debz.in` | Hobby is for personal, non-commercial projects (this is one). Functions: up to 2 GB memory and 300 s. Server rendering gives every district its own indexable page with proper titles and social preview images |
| **Read API for the UI** | Next.js **route handlers** (`/api/...`) querying Postgres, with `Cache-Control: s-maxage` so Vercel's edge serves repeats | Serverless and never asleep; a map layer hits the database about once an hour, every other request comes from the edge cache |
| **ML / public API** | **FastAPI** in Docker on **Render free** at `api.meghdristi.debz.in`, OpenAPI docs at `/docs` | 512 MB RAM, spins down after 15 min idle and takes up to ~1 min to wake, 750 instance-hours/month. So it serves only things that *need* Python: on-demand SHAP for any lat/lon, "what-if" scenarios, CSV/NetCDF exports, and the documented public API. The core UI never depends on it |
| **Database** | **Neon Postgres** with **PostGIS** and `pg_trgm` | Free plan: ~0.5–1 GB storage (docs disagree), 100 CU-hours/month, scales to zero after 5 min (wakes in well under a second). PostGIS for point-in-district and nearest-cell queries; `pg_trgm` for fuzzy place search |
| **Archive** | **GitHub Releases** | Daily forecast bundles (Parquet) and versioned model artifacts. Keeps the database small: it holds only a rolling 90 days |
| **Map tiles** | PMTiles (SoI boundaries, DEM hillshade) in Next.js `public/` | Test HTTP range requests on Vercel on Day 13; fallback is a GitHub Pages "tiles" site, which is known to serve PMTiles |
| **CI/CD** | GitHub Actions for tests and the daily pipeline; Vercel and Render auto-deploy from `main` with preview deployments per pull request | Every PR gets its own preview URL |

| Frontend library | Choice | Why |
|---|---|---|
| Map engine | **MapLibre GL JS** via `react-map-gl` | Open-source WebGL maps, no API key |
| Data layers | **deck.gl** (`@deck.gl/mapbox` overlay, interleaved) | GPU rendering of ~5k–10k grid cells with hover, transitions, animation across lead days |
| Charts | **Apache ECharts** | Time series with uncertainty bands, heatmaps, reliability diagrams |
| UI | **Tailwind CSS + shadcn/ui** | Clean, accessible components quickly |
| Client state / fetching | **Zustand** (synced to the URL) + **TanStack Query** | Every view is a shareable link |
| Binary transfer | **Apache Arrow IPC** for grid layers | Compact, typed, zero-parse |
| Validation | **Zod** (TS) and **Pydantic** (FastAPI), generated from one schema | The two backends cannot drift apart |
| Social previews | `next/og` image generation | Sharing a district link shows a mini map and tomorrow's forecast |

### 5.2 Database schema and API contract

Define both on Day 13 and build the frontend against seeded mock data while the models are being trained.

**Postgres schema (Neon)**

| Table | Contents | Approx. size |
|---|---|---|
| `cells` | id, PostGIS point/polygon, elevation, exposure index, land-cover fractions, `district_id` | 5k rows |
| `districts`, `states` | SoI-derived geometries (simplified), names, census codes | ~800 rows, ~15 MB |
| `places` | Gazetteer (district HQs, cities) with a `pg_trgm` index for search | ~10k rows |
| `forecast_issues` | issue time, model version, ECMWF run, status | 1 row/day |
| `forecast_grids` | (issue, variable, lead, product ∈ {ml_p10, ml_p50, ml_p90, ecmwf_raw, risk_*}) → Int16 `bytea` blob over all cells | ~1–2 MB/day → ~150 MB for 90 days |
| `forecast_districts` | (issue, district) → arrays of P10/P50/P90 and risk probabilities per variable and lead | ~70k rows for 90 days |
| `explanations` | (issue, cell, lead) → top-3 SHAP drivers as JSON | rolling 7 days only |
| `verification` | (valid date, variable, lead, region) → RMSE, bias, CRPS, coverage | grows slowly |
| `analysis_layers` | Trend maps, significance masks, teleconnections, climatology, triple collocation, downscaling case studies as blobs + metadata | ~50 MB, loaded once |
| `model_registry` | version, training window, metrics JSON, artifact URL in GitHub Releases | tens of rows |

Budget: **≤ 400 MB**, under the smaller documented free limit. A nightly step deletes forecast data older than 90 days
(it is already archived in GitHub Releases).

**Next.js route handlers (UI read API, edge-cached)**

| Endpoint | Returns |
|---|---|
| `GET /api/forecast/latest` | Issue metadata (time, model version, variables, scale/offset) |
| `GET /api/grid/{issue}/{variable}/{lead}/{product}` | Arrow grid layer for the map |
| `GET /api/point?lat=&lon=` | Nearest cell + district (PostGIS), 7-day forecast with bands, raw ECMWF, risk, climatology percentile, top drivers |
| `GET /api/district/{id}` | District forecast, risk, recent verification |
| `GET /api/search?q=` | Fuzzy place search |
| `GET /api/risk/top?days=3` | Ranked districts at risk |
| `GET /api/analysis/{layer}` | Climate and research layers |
| `GET /api/verification?variable=&lead=` | Live track record |

**FastAPI service (`api.meghdristi.debz.in`, documented at `/docs`)**

| Endpoint | Why it needs Python |
|---|---|
| `GET /v1/explain?lat=&lon=&lead=` | Full SHAP breakdown for any point, computed with LightGBM's built-in `pred_contrib` (no heavy `shap` dependency, fits in 512 MB) |
| `POST /v1/whatif` | Scenario tool: "what if this cell were 30% more urban / 500 m higher?", re-running the model with modified static features. A memorable demo of what the model learned |
| `GET /v1/export?bbox=&from=&to=&format=csv|netcdf` | Data downloads for researchers |
| `GET /v1/forecast`, `/v1/districts/{id}` | The same data as the UI, as a stable, versioned public API with rate limiting |
| `GET /health` | Used by the keep-warm ping and uptime checks |

India at 0.25° is only ~4–5k land cells, so a whole 7-day multi-variable forecast layer is a few KB to a couple of
MB. Every page loads well under 2 MB of data.

### 5.3 Map boundaries: a legal requirement, not a detail

India's Geospatial Data Guidelines (2021) require political maps of India to use **Survey of India (SoI) boundary
data** as the standard for national, state and other boundaries. Most default web basemaps (OpenStreetMap-based
CARTO, MapTiler, Natural Earth's default layer) draw India's external boundary differently, which is a real
compliance and credibility problem for an India-focused public website.

Plan:
- Use the **free SoI India outline** and SoI-derived state and district boundaries; convert them to PMTiles with
  `tippecanoe`. Check SoI's terms and attribution requirement on download.
- Build **our own basemap**: a terrain hillshade from the Copernicus DEM (`gdaldem hillshade` → PMTiles) + SoI
  boundaries + coastline + city labels from our gazetteer. This avoids third-party borders entirely, and a terrain-first
  look suits a project about terrain-driven weather.
- If a road/label basemap is wanted later: a Protomaps basemap extract with its boundary layers hidden, with SoI
  boundaries drawn on top. Natural Earth also publishes an India point-of-view (`_ind`) admin-0 layer for world context.

### 5.4 Site map and features

| Route | Page | What you can check there |
|---|---|---|
| `/` | **Forecast map** (home) | Full-screen India map. Variable switcher (Tmax, Tmin, rain, RH, wind, MSLP), **lead-time slider with play** (day 1–7), MeghDristi vs raw ECMWF toggle, "anomaly vs normal" mode. Hover shows values; click opens the **place panel** |
| (panel) | **Place panel** | 7-day chart with P10–P90 band, ML vs ECMWF; risk badges; "how unusual" (percentile vs 1991–2020 climatology); **"why" drivers** (top SHAP features in plain language); recent live accuracy for this region |
| `/risk` | **Extreme-weather risk** | Heavy-rain probability (IMD categories), heatwave and humid-heat (wet-bulb) risk; district choropleth; ranked "top districts at risk in the next 3 days" table |
| `/climate` | **Climate explorer** (RQ1–2) | Trend maps with significance stippling; **time machine** year slider (1951–2025) for annual/monsoon rainfall and heat days; extreme-rain frequency chart (Roxy replication); ENSO/IOD correlation maps and rolling correlation |
| `/downscaling` | **Northeast & Bengal lab** (RQ4) | **Swipe comparison** of ERA5 vs ML downscaled vs IMD observed (e.g. June 2022 Assam floods) with terrain hillshade underneath |
| `/models` | **Model lab** | Leaderboard with CIs and DM-test results; skill maps by lead; skill by region, season, elevation; reliability diagrams; **live verification track record**; SHAP summary; ablation (RQ6) |
| `/data` | **Data trust** (RQ5) | Triple-collocation error maps for IMD / IMERG / ERA5; dataset catalogue with sources, licences, update times |
| `/district/[slug]` | **District pages** (~800, server-rendered, revalidated daily) | Forecast, risk, climate trend and live accuracy for one district; indexable by search engines and shareable with a preview image |
| `/lab/whatif` | **What-if lab** (FastAPI) | Change elevation, urban fraction or vegetation for a place and see how the model's forecast responds |
| `/api-docs` | **Developer API** | Links to the FastAPI OpenAPI docs, example requests, rate limits, licence |
| `/methods` | **Methods & report** | The technical report rendered as a page (MDX), model card, data card, limitations, citations |
| `/about` | About | Project story, author, links to GitHub, Kaggle dataset, report |

Cross-cutting features:
- **Search** for any district or city (Postgres fuzzy search) and "use my location" (browser geolocation; only the
  coordinates of the nearest cell are requested, nothing is stored).
- **Shareable URLs** for every view; deep links like `/?place=kochi&var=rain&lead=2`.
- **Colour scales** that are colour-blind safe (cmocean / ColorBrewer), and IMD's own category colours for rainfall
  and warnings, with legends and units on every layer.
- **Light/dark theme**, responsive mobile layout (bottom-sheet place panel).
- Clear disclaimer on every forecast view: "Experimental research product. For official warnings see IMD."
- Stretch: Hindi and Bengali UI (`next-intl`), PWA install, email alerts for a chosen district (would need consent
  handling and an email service; only if time allows).

### 5.5 Daily pipeline (GitHub Actions, free for public repos)

```
Daily cron, timed after the ECMWF 00Z open-data run is published [verify the release time]
  1. Download the ECMWF open-data IFS 0.25° (+ AIFS) fields needed for India via ecmwf-opendata
  2. Crop to India, regrid to the IMD 0.25° grid
  3. Build features (static features cached as files; recent lags from the ERA5T / Open-Meteo archive)
  4. Run LightGBM post-processing + conformal intervals + extreme-risk classifiers on every cell (CPU, a few minutes)
  5. Aggregate to districts; compute top SHAP drivers per cell
  6. Verify forecasts issued ≥ 5 days ago against the newest ERA5T and update rolling skill + an input-drift check
  7. Load into Neon in ONE transaction: forecast_grids, forecast_districts, explanations, verification,
     then flip forecast_issues.status to 'live' (the site only ever reads the latest 'live' issue)
  8. Archive today's bundle as Parquet in the GitHub Release "forecasts-YYYY-MM"; prune Neon rows > 90 days
  9. Call the Vercel on-demand revalidation webhook so district pages and cached API responses refresh
 10. On failure: roll back the transaction (the site keeps yesterday's data), open a GitHub issue automatically;
     the site shows the data's age
```

A transaction plus a status flag means the site can never show a half-updated forecast. The **self-verification
loop** (step 6) gives the site a live, honest track record, which is a strong MLOps signal. A second, weekly workflow
re-checks drift and can retrain and register a new model version (it goes live only if it beats the current one on
the same rolling window).

### 5.6 Quality bar for the website

- Performance: initial JS < 400 KB gzipped (code-split per route, lazy-load DuckDB-WASM and ECharts), Largest
  Contentful Paint < 2.5 s, Lighthouse ≥ 90 for performance and accessibility.
- Tests: Vitest for data decoding and colour scales; **pytest** + `httpx` for FastAPI endpoints; **Playwright**
  end-to-end smoke test (map loads, click opens the panel, the lead slider changes the layer) against each Vercel
  preview deployment; Lighthouse CI on pull requests.
- Render cold starts: the core UI never calls FastAPI. Pages that do (what-if, full explanation, exports) show a
  "waking up the model server" state, and the client pings `/health` as soon as such a page opens. An external
  uptime monitor pinging `/health` every 10 minutes from 06:00 to 24:00 IST keeps it warm in Indian daytime
  (~560 h/month, inside the 750 free hours). Check Render's current policy on keep-alive pings first.
- Security: database credentials only in Vercel/Render/GitHub secrets; a read-only Postgres role for the web tiers and
  a separate write role for the pipeline; rate limiting on FastAPI (`slowapi`); CORS on FastAPI restricted to the
  site's domain except the public `/v1` routes.
- Accessibility: keyboard-navigable controls, ARIA labels on map controls, every map layer also available as a table
  or chart in the place panel.
- Monitoring: privacy-friendly, cookie-free analytics (GoatCounter, free for non-commercial sites) and a visible "data updated X hours
  ago" stamp.

### 5.7 Custom domains

| Address | Points to | DNS record at the `debz.in` provider |
|---|---|---|
| `meghdristi.debz.in` | Vercel (Next.js) | Add the domain in the Vercel project → Domains; Vercel shows the exact `CNAME` target to create for `meghdristi` |
| `api.meghdristi.debz.in` | Render (FastAPI) | Add the custom domain in the Render service settings; create the `CNAME` it shows for `api.meghdristi` |

Both platforms issue HTTPS certificates automatically once the records resolve. If `debz.in`'s DNS is on Cloudflare,
set these records to "DNS only" (grey cloud) so the platforms can issue their certificates.

---

## 6. Repository and engineering standards

```
MeghDristi/
├─ README.md                 # results-first: headline numbers, maps, live link
├─ docs/BLUEPRINT.md         # this file
├─ docs/REPORT.md            # final paper-style technical report
├─ docs/MODEL_CARD.md, docs/DATA_CARD.md
├─ configs/                  # YAML: regions, periods, features, model params
├─ data/                     # (git-ignored) raw/ interim/ features/ + catalog.yaml
├─ notebooks/                # 01_eda ... 09_xai, narrative only; logic lives in src/
├─ src/meghdristi/
│   ├─ data/                 # downloaders, QC, regridding
│   ├─ features/             # static + dynamic features, leakage-safe
│   ├─ stats/                # trends, field significance, DM test, bootstrap, triple collocation
│   ├─ models/               # baselines, lgbm, gwr, tft, unet, conformal
│   ├─ evaluation/           # metrics, splits (temporal, spatial-block), reports
│   ├─ serving/              # daily pipeline: ECMWF fetch, inference, verification
│   └─ db/                   # SQL migrations, loaders (COPY into Neon), retention job
├─ api/                      # FastAPI service (Dockerfile, app/, tests/), deployed to Render
├─ web/                      # Next.js app (App Router, TypeScript), deployed to Vercel
│   ├─ app/                  # routes: / , /risk, /climate, /district/[slug], /models, /lab/whatif, api/ handlers
│   ├─ components/map/       # MapLibre + deck.gl layers, colour scales, legends
│   ├─ lib/                  # db client (read-only role), Arrow encoding, Zod schemas
│   ├─ public/tiles/         # PMTiles: SoI boundaries, hillshade
│   └─ tests/                # Vitest unit + Playwright e2e
├─ schema/                   # one source of truth: JSON Schema → Zod (web) + Pydantic (api, pipeline)
├─ tests/                    # Python unit tests: metrics, leakage, feature functions, QC, loaders
├─ .github/workflows/        # ci.yml, daily_forecast.yml, weekly_retrain.yml
├─ pyproject.toml, uv.lock   # uv-managed, pinned
├─ web/package.json + lockfile  # pnpm
└─ Makefile                  # make data | features | train | evaluate | load | web | api
```

- **Schema sync:** the database and API shapes are defined once in `schema/` and generated into Zod and Pydantic
  models, tested on both sides, so a pipeline change cannot silently break the site.
- **Migrations:** plain SQL migrations applied by the pipeline (or `alembic`); a seed script loads mock data so the
  website can be developed before the models exist.

- **Environment:** `uv` with a pinned lockfile; Python 3.12 (already installed). GPU notebooks on Kaggle install the
  same package from the GitHub repo.
- **Quality:** `ruff`, `pytest` (metric functions are tested against hand-computed examples; a leakage test checks that
  no feature uses future data), pre-commit, CI on every push.
- **Reproducibility:** fixed seeds, `data/catalog.yaml` with checksums, MLflow run IDs referenced in the report,
  Zenodo DOI for the release. DVC is optional; the catalog + idempotent downloaders cover most of it in 30 days.

---

## 7. 30-day roadmap

Effort assumes ~6–8 focused hours a day. Each week ends in something demonstrable. Items in *italics* are cut first if
time runs short.

### Week 1 (Days 1–7): data foundation

| Day | Work | Done when |
|---|---|---|
| 1 | Accounts (CDS, GEE, Kaggle, Vercel, Render, Neon; MOSDAC if wanted). Repo scaffold, `uv`, CI, Makefile. **Kick off ERA5/ERA5-Land downloads** | CDS jobs queued; CI green |
| 2 | IMD rain + temp via `imdlib`; climate indices; Open-Meteo previous-runs pull for 100 to 500 locations, staged by API quota (Feb 2024 – Nov 2026) | Raw files + catalog entries |
| 3 | GEE exports: DEM stats, WorldCover fractions, MODIS NDVI/LST climatology, GHSL, *IMERG daily* | Static feature COGs |
| 4 | Regridding to the IMD 0.25° grid, unit harmonisation, UTC↔IST alignment, Zarr cubes | `interim/` cubes load in < 10 s |
| 5 | QC suite + homogeneity tests + data-quality report; location sampling for the forecasting track | QC report HTML |
| 6–7 | EDA pass 1: climatologies, distributions, dataset intercomparison, case studies; **publish the curated cube as a Kaggle Dataset** | EDA notebook; Kaggle dataset live |

### Week 2 (Days 8–14): statistics, features, baselines

| Day | Work | Done when |
|---|---|---|
| 8–9 | **RQ1:** trends + FDR field significance, Roxy replication extended to 2025, wet-bulb trends, GEV return levels | Trend maps + replication table |
| 10 | **RQ2:** ENSO/IOD partial and rolling correlations, EOF analysis, *regionalisation clustering* | Correlation maps |
| 11 | Semivariograms → spatial CV block size; split definitions + leakage tests; feature pipeline (static + dynamic + NWP) | `evaluation/splits.py` tested; feature table in GeoParquet |
| 12 | Feature selection; baselines (climatology, persistence, raw NWP, ridge) with the full metric suite | First scorecard |
| 13 | **Web foundation:** Neon project + PostGIS; schema migrations (§5.2); load cells, districts, places; seed mock forecasts; SoI boundaries and DEM hillshade → PMTiles; test PMTiles range requests on Vercel | Database populated with real geography + mock forecasts |
| 14 | **Web skeleton:** Next.js + MapLibre + deck.gl; `/api/grid` route handler from Neon; India grid layer; Vercel deploy on `meghdristi.debz.in` with preview deploys per PR | `https://meghdristi.debz.in` shows a map of India with a mock forecast layer |

### Week 3 (Days 15–21): models, tuning, explanation

| Day | Work | Done when |
|---|---|---|
| 15–16 | **RQ3:** LightGBM post-processing for 6 targets × leads 1–7; quantile + conformal; Optuna tuning | Beats raw NWP on ≥ some targets, with DM tests |
| 17 | TFT or N-HiTS on Kaggle; *Chronos-Bolt zero-shot*; GWR | Model comparison table |
| 18–19 | **RQ4:** U-Net downscaling on Kaggle vs bilinear and BCSD; leave-region-out test; June 2022 Assam floods case study | Downscaling metrics + figures |
| 20 | Extreme-event classifiers (heavy rain, heatwave, humid heat); reliability + PR-AUC | Risk models saved |
| 21 | **XAI:** SHAP global/spatial maps, lapse-rate check, *RQ6 ablation*; *RQ5 triple collocation* | XAI notebook + figures |

### Week 4 (Days 22–30): product, deployment, story

| Day | Work | Done when |
|---|---|---|
| 22 | Daily pipeline: ECMWF open data → inference on all cells → transactional load into Neon → archive to Releases → revalidate Vercel; cron + failure alert; load the research analysis layers | Real forecasts appear on the site daily |
| 23 | Website: **Forecast map** with real data (variable switcher, lead slider, ML vs ECMWF toggle, legends, hover) + `/api/point` | Home page works end to end |
| 24 | Website: **place panel** (7-day chart with bands, "how unusual", top drivers), search, shareable URLs, **district pages** with preview images | Click anywhere → full detail; `/district/ernakulam` renders server-side |
| 25 | **FastAPI on Render:** `/v1/forecast`, `/v1/explain`, `/v1/whatif`, *`/v1/export`*; Docker, tests, rate limits, `api.meghdristi.debz.in`; what-if lab page | `/docs` live; what-if works from the site |
| 26 | Website: **Risk** + **Model lab** (leaderboard, skill maps, reliability, live verification) + **Climate explorer** (trend maps, time machine, Roxy replication); *Downscaling swipe*, *Data trust* | Research results are browsable |
| 27 | Hardening: mobile layout, dark mode, loading/error/cold-start states, Lighthouse, Playwright on preview deploys, security review (roles, secrets, CORS) | Lighthouse ≥ 90; e2e green |
| 28–29 | `REPORT.md` (also rendered at `/methods`), model card, data card, README with headline results, architecture diagram and GIFs of the site; *blog post / LinkedIn write-up* | Docs complete |
| 30 | Buffer, Zenodo release, final review of every reported number | v1.0 tagged |

The full-stack website takes about 8 days of the month. That time comes from compressing Week 2 (features and
baselines share days), moving triple collocation to a stretch item, and building the frontend against seeded mock
data from Day 14 so it never waits for the models.

### Minimum viable flagship (if things slip)

RQ1 + RQ3 (LightGBM vs raw NWP with honest skill scores) + XAI + the Next.js website with **Forecast map, place
panel, district pages, Climate explorer, Model lab and Methods**, fed by the daily pipeline through Neon. Cut in this
order: Data trust page, Downscaling page (show RQ4 as figures in `/methods`), `/v1/export`, what-if lab, i18n. The
FastAPI service is the last web piece added, so if it slips, the website still works completely without it. RQ4
itself falls back to LightGBM downscaling with terrain features if the U-Net runs late.

---

## 8. Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| CDS queue delays | High | Start Day 1; use the daily-statistics product; ARCO-ERA5 Zarr or Open-Meteo ERA5 as fallback |
| ML does not beat ECMWF for some variables | Medium-high | Expected and fine: report where it does and does not help. Post-processing usually helps most for near-surface temperature in complex terrain |
| IMD temperature inhomogeneity (post-2008) | Medium | Homogeneity tests; ERA5 for temperature trends; state the caveat |
| Rainfall is hard (zero-inflated, heavy tails) | High | Two-part models, SEEPS/CSI rather than RMSE alone, probabilistic outputs |
| Website eats the month | High | Data contract + mock data on Day 13 so the site is built in parallel; strict MVP page list; reuse shadcn/ui components rather than custom design |
| Wrong India boundaries on the map | Medium | SoI boundary data only; own hillshade basemap; no third-party border layers |
| Neon storage cap (0.5–1 GB) or compute hours | Medium | ≤ 400 MB budget, 90-day retention with Releases archive, Int16 blobs instead of one row per value, edge caching so the database is rarely hit |
| Render cold starts (~1 min) hurt UX | High | Core UI never calls FastAPI; cold-start states; daytime keep-warm ping; FastAPI can also run as a Vercel Python function if the dependencies fit |
| Free-tier terms change (Vercel / Render / Neon) | Medium | Standard tech everywhere: Next.js runs on Netlify or Cloudflare, FastAPI on any Docker host (Koyeb, HF Spaces, Fly), Postgres on Supabase. Each move is a config change plus a DNS record |
| Vercel Hobby is non-commercial only | Low | This is a personal research project with no ads or paid features; keep it that way |
| ECMWF open-data format or timing changes | Low-medium | Pin the client version; the cron keeps yesterday's forecast and raises an issue instead of publishing broken data |
| Kaggle GPU quota (~30 h/week, varies) | Low-medium | Small U-Net, mixed precision, patches; laptop GPU (4 GB) for debugging |
| Scope creep | High | Week-end gates; MVP defined above; stretch items in italics are cut first |
| Open-Meteo fair-use limits | Low | Batch coordinates, cache, one pull per day for 500 points |

---

## 9. What else can be done (beyond the core)

Ranked by resume value per hour of effort.

1. **Drought monitoring with SPI/SPEI** (`climate-indices` package): cheap to add, very relevant for agriculture.
2. **Urban heat island study** for Indian metros (MODIS LST + GHSL + ERA5): day/night UHI intensity, trends.
3. **Monsoon onset over Kerala prediction**: a crisp, famous target (IMD forecasts it with ±4 days). Small-sample, so
   it is a good place to show careful statistics (leave-one-year-out, small-N uncertainty).
4. **Causal discovery (PCMCI)** of the ENSO/IOD/monsoon links: distinctive and research-grade.
5. **Cyclone-risk layer** from IBTrACS (landfall frequency and intensity by coastal district).
6. **CMIP6 future projections** (NEX-GDDP-CMIP6 on GEE): "heat risk in 2050 under SSP2-4.5 vs SSP5-8.5", reusing the
   bias-correction methods from RQ4.
7. **Flood link:** rainfall extremes → GloFAS river discharge for one basin (Brahmaputra or Teesta for the deep-dive).
8. **INSAT-3D nowcasting** (0–6 h rain from IR imagery with ConvLSTM): impressive but data access and time are
   uncertain; a follow-up project rather than part of this month.
9. **Publish the curated "India Weather Cube"** as a Kaggle/HF dataset with a starter notebook: visibility and citations.
10. **Write it up as a short arXiv-style preprint** or a conference workshop paper (e.g. Climate Change AI workshops).

---

## 10. Resume framing (target bullets, fill numbers in at the end)

- Built **MeghDristi**, an end-to-end geospatial ML platform for India that fuses 40+ years of IMD, ERA5, satellite
  (GPM IMERG, MODIS) and 30 m terrain data (~X GB) into a reproducible pipeline and a public, auto-updating
  full-stack website (Next.js, MapLibre/deck.gl, FastAPI, PostGIS) serving daily forecasts for ~4,500 grid cells
  and ~800 districts at zero hosting cost.
- Improved ECMWF 1–7 day forecasts of 2 m temperature by **X% RMSE** (Diebold–Mariano p < 0.01) using a LightGBM
  post-processing model with terrain-aware features and **conformal intervals with Y% empirical coverage**.
- Downscaled monsoon rainfall over Northeast India and West Bengal with a terrain-conditioned U-Net, improving extreme-rain (R95p)
  skill by **X%** over quantile mapping under leave-region-out validation.
- Replicated and extended a *Nature Communications* finding to 2025, showing a **X-fold** rise in widespread extreme rain
  events (field-significant, FDR-controlled), and quantified the weakening ENSO–monsoon link.
- Explained models with spatial SHAP, recovering a physically consistent **−X °C/km** lapse rate and urban heat-island effects.

---

## 11. Decisions needed from you

1. **Deep-dive region: decided, Northeast India + West Bengal.** The strongest orographic rain on Earth (Meghalaya),
   the Himalayan foothills and Brahmaputra floods, plus the Bengal delta and cyclone coast in one box. Caveats: IMD
   gauge density is low in the Northeast (a data-quality finding in itself, and a reason to check IMERG there), and
   the box includes parts of Bangladesh, Bhutan and Myanmar where IMD gridded data is empty, so IMD-based training
   and scoring mask to Indian cells. Other candidates that were considered: Western Ghats, Indo-Gangetic plain / Delhi,
   Uttarakhand Himalaya.
2. **Accounts.** You need to create CDS, Earth Engine, Kaggle, Vercel, Render and Neon accounts yourself (Day 1).
3. **GitHub repo: decided.** `MeghDristi` (private for now). A public repo gets free GitHub Actions minutes for the daily pipeline.
4. **Web address and spelling: decided.** `meghdristi.debz.in` (Vercel) and `api.meghdristi.debz.in` (Render), set up per §5.7.
   The project is spelled **MeghDristi** (Latin script) everywhere: repo, Python package `meghdristi`, site title and domain.
5. **INSAT-3D (MOSDAC):** register now if you want the option, since approval can take time; otherwise drop it.

---

## 12. Key references

**Datasets and benchmarks**
- Pai et al. (2014), *Mausam*: IMD 0.25° daily gridded rainfall. · Srivastava et al. (2009): IMD 1° temperature.
- Hersbach et al. (2020), *QJRMS*: ERA5. · Muñoz-Sabater et al. (2021), *ESSD*: ERA5-Land.
- Rasp et al. (2024), *JAMES*: WeatherBench 2 ([arXiv:2308.15560](https://arxiv.org/abs/2308.15560)).
- [imdlib](https://imdlib.readthedocs.io/en/stable/) · [IMD rainfall on GEE](https://developers.google.com/earth-engine/datasets/catalog/IMD_RAINFALL) ·
  [Open-Meteo historical](https://open-meteo.com/en/docs/historical-weather-api) / [previous runs](https://open-meteo.com/en/docs/previous-runs-api) ·
  [ECMWF AIFS open data](https://www.ecmwf.int/en/forecasts/datasets/aifs-machine-learning-data) ·
  [IMERG V07 on GEE](https://developers.google.com/earth-engine/datasets/catalog/NASA_GPM_L3_IMERG_V07) ·
  [Copernicus DEM on GEE](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30) ·
  [NOAA PSL DMI](https://psl.noaa.gov/data/timeseries/month/DMI) · [MOSDAC](https://mosdac.gov.in) ·
  [GEE noncommercial tiers](https://developers.google.com/earth-engine/guides/noncommercial_tiers)

**Climate science**
- Roxy et al. (2017), *Nat. Commun.* 8:708: threefold rise in widespread extreme rain over central India ([PubMed](https://pubmed.ncbi.nlm.nih.gov/28974680)).
- Kumar, Rajagopalan & Cane (1999), *Science*: weakening ENSO–monsoon relationship.
- Moist heatwaves in India from ERA5, 1940–2023, *Climate Dynamics* (2025) ([link](https://link.springer.com/article/10.1007/s00382-025-08023-w)).
- IMD heat-wave definitions ([IMD PDF](https://mausam.imd.gov.in/pdfs/heatcolduser/Definition.pdf)).

**ML for weather**
- Lam et al. (2023), *Science*: GraphCast. · Bi et al. (2023), *Nature*: Pangu-Weather. · Lang et al. (2024): AIFS.
- Rasp & Lerch (2018), *MWR*: neural networks for post-processing ensemble forecasts.
- Kumar et al. (2022): deep-learning precipitation downscaling over India, IMD ([arXiv:2207.00808](https://arxiv.org/abs/2207.00808)).
- MAUNet-Light (2026): lightweight U-Net for IMD precipitation bias correction ([arXiv:2602.12980](https://arxiv.org/abs/2602.12980)).
- Baño-Medina et al. (2020), *GMD*: intercomparison of deep-learning statistical downscaling.
- Singh et al. (2026): ML bias correction of NCMRWF Tmax/Tmin at 179 IMD stations ([RSC](https://pubs.rsc.org/en/content/articlehtml/2026/va/d6va00077k)).
- Conformal calibration of AI weather forecasts (2026) ([arXiv:2606.19642](https://arxiv.org/abs/2606.19642)).
- LightGBM for extreme precipitation quantiles ([arXiv:2302.03606](https://arxiv.org/abs/2302.03606)).

**Statistics and evaluation**
- Roberts et al. (2017), *Ecography*: cross-validation for spatial/temporal structure.
- Wilks (2016), *BAMS*: field significance and FDR ("the stippling shows statistically significant grid points").
- Gneiting & Raftery (2007), *JASA*: proper scoring rules. · Diebold & Mariano (1995).
- Rodwell et al. (2010), *QJRMS*: SEEPS. · Roberts & Lean (2008): Fractions Skill Score.
- Stoffelen (1998): triple collocation. · Stull (2011), *JAMC*: wet-bulb approximation.
- Hamed & Rao (1998): modified Mann–Kendall.

**Web stack and mapping rules**
- [India Geospatial Data Guidelines 2021 (DST)](https://dst.gov.in/sites/default/files/Final%20Approved%20Guidelines%20on%20Geospatial%20Data.pdf):
  SoI boundary data is the standard for political maps of India.
- [Survey of India online maps portal](https://onlinemaps.surveyofindia.gov.in) (free India outline, boundary databases) ·
  [Natural Earth point-of-view layers](https://www.naturalearthdata.com/about/disputed-boundaries-policy/)
- [deck.gl with MapLibre](https://deck.gl/docs/developer-guide/base-maps/using-with-maplibre) ·
  [PMTiles](https://docs.protomaps.com/pmtiles/) · [deck.gl-raster (COG/Zarr)](https://developmentseed.org/datacube-guide/latest/visualization/deck.gl-raster.html)
- [Vercel Hobby plan](https://vercel.com/docs/plans/hobby) · [Vercel function limits](https://vercel.com/docs/functions/limitations) ·
  [Render free tier](https://render.com/docs/free) · [Neon free plan](https://neon.com/docs/introduction/free-plan) ·
  [Supabase free-project pausing](https://supabase.com/kb/faqs/platform/free-project-pausing)
- [PMTiles on GitHub Pages](https://til.simonwillison.net/gis/pmtiles) (tile fallback) ·
  [Protomaps: static hosts and range requests](https://protomaps.com/blog/dynamic-maps-static-storage)

**Context**
- Bharat Forecast System (6 km, IMD operational since May 2025) ([PIB](https://pib.gov.in/PressReleasePage.aspx?PRID=2150829)): a reference point
  for what operational Indian NWP resolution looks like.
