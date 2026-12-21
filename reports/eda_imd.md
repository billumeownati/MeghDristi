# IMD exploratory analysis, pass 1 (baseline 1991-2020)

Cells: 4964 land cells on the 0.25 degree grid. Rain is 0.25 degree native; tmax and tmin are a **1 degree** product shown on the finer grid, and are least reliable in the mountains (see docs/DATA_CUBES.md).

## Rainfall climatology

| quantity | min | median | max |
|---|---|---|---|
| annual rainfall (mm) | 0 | 971 | 8917 |
| June-September share (%) | 11 | 82 | 98 |
| wet-day frequency (%) | 0 | 20 | 58 |
| rain per wet day (mm) | 6.7 | 13.0 | 52.2 |
| rain on days above the 95th wet-day percentile (% of total) | 19 | 26 | 46 |

![rain](eda_imd_rain.png)

## Zero-filled rainfall (data gap marker)

A whole calendar year with exactly 0 mm cannot be real rain for these cells, so it marks missing input that the grid fills with zero. 130 cells have at least one such year (2124 cell-years in 1951-2025). The worst years are 2011 (96 cells), 2012 (79 cells), 2006 (78 cells), 2007 (62 cells), 1954 (61 cells). 10 cells are zero in at least 70 of 75 years (Tripura, West Bengal and Arunachal Pradesh border cells); they are in the land mask only because they hold rain in one year. Column `zero_rain_years` in `data/interim/eda/imd_cell_climatology.parquet`.

## Temperature climatology

![temperature](eda_imd_temperature.png)

## Annual cycle by state

![cycles](eda_imd_cycles.png)

All states: `data/interim/eda/imd_state_cycles.csv`.

## Rainfall distribution

Wet-day amounts are fitted with a gamma distribution per cell (Thom's closed-form maximum likelihood). The median shape is 0.98 (range 0.75 to 1.20, 2nd to 98th percentile). The observed 99th percentile of wet-day rain is a median of 1.33 times the gamma value, and exceeds it in 100% of cells.

![distribution](eda_imd_distribution.png)

## Autocorrelation

| variable | lag 1 | lag 2 | lag 3 | lag 5 | lag 10 |
|---|---|---|---|---|---|
| rain (JJAS) | 0.30 | 0.11 | 0.06 | 0.04 | 0.01 |
| tmax | 0.83 | 0.65 | 0.52 | 0.36 | 0.19 |
| tmin | 0.80 | 0.60 | 0.45 | 0.29 | 0.17 |

| variable | correlation falls below 1/e at (km) |
|---|---|
| rain (JJAS anomalies) | 145 |
| tmax (native 1 degree nodes) | 937 |
| tmin (native 1 degree nodes) | 901 |

Temperature correlations use only the 309 native 1 degree nodes, because neighbouring 0.25 degree cells copy the same value. Rain uses 1,200 randomly chosen cells.

![autocorrelation](eda_imd_autocorrelation.png)

## Leading modes of monsoon rainfall variability

EOFs of June-September rainfall summed in 24 pentads per year (1951-2025, 1800 samples), sqrt(cos lat) weighted.

| mode | variance explained (%) |
|---|---|
| 1 | 16.5 |
| 2 | 7.3 |
| 3 | 5.8 |

![eof](eda_imd_eof.png)

## Case studies

Windows are my choice for a first look. 'Normal' is the same dates averaged over the baseline years.

| event | window | cells | mean total (mm) | normal (mm) | ratio | wettest cell (mm) | wettest day (mm) |
|---|---|---|---|---|---|---|---|
| Kerala floods, August 2018 | 2018-08-01 to 2018-08-20 | 68 | 707 | 298 | 2.4 | 1560 | 301 |
| Assam and Meghalaya floods, June 2022 | 2022-06-10 to 2022-06-20 | 163 | 620 | 184 | 3.4 | 3764 | 979 |
| Cyclone Remal, May 2024 | 2024-05-26 to 2024-05-28 | 139 | 63 | 22 | 2.9 | 198 | 143 |

North India heat, 2024-05-15 to 2024-06-20 (Rajasthan, Delhi, Haryana, Punjab, Uttar Pradesh; 1042 cells, 1 degree product): mean tmax 42.3 C against a normal of 39.9 C, peak 48.1 C, and 25 days on which some cell reached 45 C.

## Interpretation and decisions (written 2026-12-21 for the run above)

**What the data look like.** The climatology matches what is known about India: the Western Ghats and the north-east hills
are the wettest places (annual means up to about 8,900 mm in a 0.25 degree cell), the north-west is driest, and the
median cell gets 82% of its rain in June-September. Only the far north (winter western disturbances) and the southeast coast
(northeast monsoon) get a clearly smaller monsoon share. About one day in five is wet (at least 1 mm), with a median of 13 mm on
a wet day and over 25 mm along the west coast.

**1. Zero-filled rainfall is a real data problem and the earlier QC did not catch it.** 130 cells have at least one
calendar year with exactly 0 mm (2,124 cell-years), concentrated in 2011, 2012, 2006, 2007 and 1954. Ten cells on the
Tripura, West Bengal and Arunachal Pradesh edges are zero in 74 of 75 years and are in the land mask only because of one
year's rain. A year of exactly 0 mm is not possible, so these are gaps filled with zero. Decisions: (a) exclude the ten cells from
rain training and scoring; (b) treat cell-years with an all-zero year as missing for rain; (c) add this check to
`meghdristi qc imd`. The 2011 and 2012 peaks agree with the repeated-value artefact found in the QC for those years.

**2. Rain amounts are heavy-tailed, so a gamma fit is not enough.** The gamma shape is close to 1 (median 0.98, so close to
an exponential), and the observed 99th percentile of wet-day rain is a median of 1.33 times the gamma value, higher in every cell. The
fit is good in the body and low in the tail (see the Jaisalmer panel). For the rain models: a wet/dry model plus an amount
model that can produce a heavy tail, and extreme-rain thresholds taken from empirical quantiles, not from a fitted gamma.

**3. Memory is short for rain and long for temperature.** Daily rain anomalies have lag-1 autocorrelation 0.30 and are gone
by lag 3; tmax and tmin are about 0.8 at lag 1 and still 0.17 to 0.19 at lag 10. So persistence is a strong baseline for
temperature at 1 to 2 days and nearly useless for rain; lag features need about 3 days for rain and about 7 to 10 for
temperature; block bootstraps of temperature should use blocks of about 10 days or more.

**4. Spatial scales set the cross-validation block size.** Daily rain anomalies fall below 1/e at about 145 km; temperature
anomalies at about 900 to 940 km (measured on the 309 native 1 degree nodes, 100 km bins, so rough). Proposal for the spatial
folds: start with blocks of about 5 degrees (about 500 km) and test sensitivity at about 300 km and about 1,000 km. A block that is
as large as the temperature range would leave too few folds on a country 3,000 km across, so temperature skill from spatial
CV will be somewhat optimistic; state that when reporting.

**5. Leading modes.** EOF 1 (16.5%) has opposite signs over the west coast and central India versus the Himalayan foothills
and the north-east, which is the known active/break pattern of the monsoon. EOF 2 (7.3%) puts the west coast and the north-east hills
together (an orographic rain mode) and EOF 3 (5.8%) contrasts the Gangetic plain with the peninsula. With 75 years of strongly
autocorrelated pentads, I would not claim that EOF 2 and EOF 3 are separate modes; their variances are close.

**6. Case studies run through the cube.** Kerala 1 to 20 August 2018 averaged 707 mm against a normal of 298 mm (2.4 times).
Assam and Meghalaya 10 to 20 June 2022 averaged 620 mm against 184 mm (3.4 times) with a 979 mm day, the same value found in the QC.
West Bengal in the three days of Remal (26 to 28 May 2024) averaged 63 mm against 22 mm. The north-India heat window had a
mean tmax of 42.3 C against 39.9 C normal and a peak of 48.1 C; these temperatures come from the 1 degree product.

**Not done yet (next EDA pass).** Rainfall regionalisation (clustering) and comparison with IMD's 36 meteorological
subdivisions (needs those boundaries, so state means are used here), proper semivariograms and Moran's I, wet-bulb maps, and the
IMD versus ERA5 versus IMERG intercomparison (ERA5 is still downloading; IMERG is not exported yet). The cell-level table is saved as
`data/interim/eda/imd_cell_climatology.parquet` for the baselines and the feature work.
