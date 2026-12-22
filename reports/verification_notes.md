# Forecasts against observations: what the numbers say (2026-12-22)

Tables are in `verification.md` (August 2025 to May 2026, 100 places, months the models never saw).

## Findings

1. **The correction holds up on new months.** Average error (MAE) is lower than raw ECMWF's for all three variables,
   at every lead, in both periods and in every single month. One day ahead: maximum temperature 0.94 against 1.76 degC
   (2025) and 1.15 against 1.79 (2026); minimum temperature 0.88 against 1.32 and 1.03 against 1.49.
2. **Large departures from ECMWF are usually right.** Where the two differ by more than 3 degC one day ahead, ours is
   closer to the observation in 70-86% of cases for maximum temperature and 82-83% for minimum temperature. Night
   forecasts well below ECMWF's, the case that prompted this check, are right far more often than not, but not always.
3. **Rain is the weak point.** The middle value runs low: -2.4 mm/day against observations from August to December
   2025, -0.9 from January to May 2026, while raw ECMWF's bias is near zero. It is a median, which sits below the
   average for rain by nature. By root-mean-square error, which punishes big misses, raw ECMWF was slightly better
   at days 1 to 4 in August-December 2025 (11.9-12.5 against 12.3-12.7 mm).
4. **The temperature bands are not quite calibrated on new months.** The 80% band held 84-90% of the time for maximum
   temperature (too wide) and 72-75% for minimum temperature (too narrow).
5. **Risk levels behave as in the backtest.** Cold waves: 73% of events caught one day ahead, 52% false alarms (95
   events). Heat waves: 45% caught, 67% false (100 events, March-May 2026). Heavy rain: 32% caught, 73% false.

## What this does not show

- The inputs are archived ECMWF forecasts. The website uses the newest run available at 05:00 IST, so its own skill
  can differ; the daily `pipeline verify` step measures that as days pass.
- June to November 2026, including a whole monsoon, is not in this run.
- 2026 observations are near-real-time: on shared days in late 2025 they differed from the final grids by about
  0.7-0.8 degC on average for temperature (minimum runs 0.3 degC warm), and hardly at all for rain.
- 100 places; no confidence intervals.
