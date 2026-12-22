# Forecasts against observations: what the numbers say (2026-12-22)

Tables are in `verification.md` (August 2025 to July 2026, 100 places, months the models never saw).

## Findings

1. **The correction holds up on new months.** Average error (MAE) is lower than raw ECMWF's for all three variables, at
   every lead, in both periods. One day ahead: maximum temperature 0.94 against 1.76 degC (2025) and 1.21 against 1.85
   (2026); minimum temperature 0.88 against 1.32 and 1.01 against 1.45; rain 4.20 against 4.43 and 3.01 against 3.18 mm.
   Month by month it is lower every time for temperature. Rain has three exceptions, two of them in dry months:
   November 2025 and February 2026 go to raw ECMWF and April 2026 is a tie.
2. **Large departures from ECMWF are usually right.** Where the two differ by more than 3 degC one day ahead, ours is
   closer to the observation in 68-87% of cases for maximum temperature and 81-83% for minimum temperature.
3. **Showing expected rain fixed the low bias, at a price.** The median ran 1.4-2.4 mm/day low. The expected amount is
   within +0.1 to +0.3 mm, and its RMSE is now below raw ECMWF's at every lead in both periods (one day ahead 11.05
   against 11.90, and 9.05 against 9.99). The price:
   - MAE is higher than the median's (4.20 against 3.68 in 2025), as expected: the median is the best guess for that
     measure.
   - Light rain is forecast too often: days of 2.5 mm or more 1.6-2.0 times as often as observed (median about 1.0,
     raw ECMWF 1.3-1.6).
   - Very heavy rain (64.5 mm) is still rare in the forecast: 0.05-0.42 times as often as observed, against 0.25-0.89
     for raw ECMWF. The median never forecast it at all. For heavy rain, the risk layer is the thing to read.
4. **The temperature bands are not quite calibrated on new months.** The 80% band held 82-90% of the time for maximum
   temperature (too wide) and 71-75% for minimum temperature (too narrow).
5. **Risk levels behave as in the backtest.** One day ahead: cold waves 73% of events caught, 52% false alarms (95
   events); heat waves 38% caught, 74% false (131 events); heavy rain 41% caught, 74% false (251 events).

## What this does not show

- The inputs are archived ECMWF forecasts. The website uses the newest run available at 05:00 IST, so its own skill
  can differ; the daily `pipeline verify` step measures that as days pass.
- August to November 2026 is not in this run.
- 2026 observations are near-real-time: on shared days in late 2025 they differed from the final grids by about
  0.7-0.8 degC on average for temperature (minimum runs 0.3 degC warm), and hardly at all for rain.
- 100 places; no confidence intervals.
- The rain method was chosen on the training period, but the decision to change it came from looking at these months.
