# Where the post-processing helps: reading `explain.md` (2026-12-21)

The numbers: `explain.md`, `explain_strata.csv`, `explain_locations.csv`, `explain_groups.csv`, `explain_corrections.csv`.
The model is the production LightGBM (no observation input) scored at **unseen locations**: each test location's
10 x 10 degree block is held out of training. Day 3 unless stated.

## What stands out

1. **It beats raw ECMWF almost everywhere, by a lot for temperature.** RMSE falls 25% for Tmax, 28% for Tmin and 9% for
   rain. The skill map shows green at most of the ~100 locations; the exceptions are scattered locations in northwest
   and central India for Tmin and Tmax (a few orange dots), not a region-wide failure.
2. **The biggest gains are on the coast, in the northeast and in the Ghats.** Tmax RMSE falls 44% on the west coast and
   Ghats, 38% in the northeast, 42% in the peninsular interior, against 11% in northwest India and 16% in central India.
   Where raw ECMWF is already close to IMD (the central plains), there is less to fix.
3. **Against bias-corrected ECMWF the picture is mixed, and that comparison is not level.** Bias correction uses each
   test location's own error history; the LightGBM model has never seen that location. So bias correction has an
   advantage and still loses to the model for Tmax overall (skill 0.39 vs 0.33), clearly in the northeast (0.30 vs 0.04),
   on the west coast (0.36 vs 0.07), over the Gangetic plain (0.40 vs 0.23) and in Oct-Nov (0.37 vs 0.11). It loses to
   bias correction in northwest India (0.35 vs 0.40), at 200-500 m (0.43 vs 0.47) and in Mar-May (0.53 vs 0.58). For Tmin
   bias correction is better overall (0.46 vs 0.40), clearly so in central India and the Gangetic plain; the model wins in
   the northeast, on the west coast and in the monsoon (0.12 vs -0.03). Practical reading: for a location with a long
   local record, a bias correction is hard to beat for Tmin; the model matters most where there is no record.
4. **Rain:** skill 0.14 against -0.02 for bias correction (which does nothing for rain). The relative gain is smallest in
   the monsoon (7% RMSE cut) and largest in Dec-Feb (16%) and Mar-May (15%). Rain is scored on all elevations, including
   the high mountains, where the skill is near zero (2000 m and above 0.02; 1000-2000 m is negative, 3 locations).
5. **What it looks at.** For temperature about 30% of the model's attention is the ECMWF forecast of the same variable;
   terrain plus land cover is 30% (Tmax) to 36% (Tmin), local climate 18-22%, other ECMWF variables 13-21%. For rain the
   other ECMWF variables (humidity, pressure, wind, temperature) carry 40%, the rain forecast itself 28%. The shares
   hardly change from day 3 to day 7.
6. **What it changes.** Below 500 m the model lowers the Tmin forecast by about 1 degree C on average (raw ECMWF runs warm at
   night against IMD) and raises Tmax by 0.3. At 500-1000 m it raises Tmax by 2.0 and Tmin by 0.9: raw 0.25 degree
   ECMWF cells there are cooler than IMD's 1 degree nodes, a height effect, not weather skill. It cuts rain by about
   0.5 to 1.5 mm a day at 200-2000 m.

## Caveats

- **Small samples per stratum.** Temperature has 77 locations below 1000 m (six each in the northeast and the Gangetic
  plain), one year of NWP archive, and no confidence intervals in these tables. Differences of 0.02 to 0.05 in skill
  between strata are within noise; the large ones (northeast, west coast, bias correction at the Gangetic plain) are more
  reliable but I have not bootstrapped them. The scorecard's day-level bootstrap is the right tool to add.
- Elevation is the cell mean from the terrain features, not the station height; IMD's 1 degree temperature makes the
  500-1000 m band especially a mix of height and grid effects.
- The contribution shares are in-sample on a model fitted to all months and describe the model, not the atmosphere;
  correlated inputs split credit (the ECMWF temperature and the local climate are strongly related).
- The mean change in item 6 is also in-sample and averaged over all days; it includes the cold lead-6/7 step correction
  noted in `baselines_notes.md`.
