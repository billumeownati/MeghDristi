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
