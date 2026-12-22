/**
 * Numbers shown on /research. Every value is copied from a generated report in reports/ (the file is named
 * next to each block); nothing here is computed in the browser. Regenerate the reports, then update this file.
 */

export const LEADS = [1, 3, 5, 7] as const;

/** reports/baselines_scorecard.csv, "100 NWP locations, Aug 2024-Jul 2025", MSE skill score vs climatology. Temperature below 1,000 m. */
export type SkillSeries = { key: string; label: string; values: number[] };
export const SKILL: Record<"tmax" | "tmin" | "rain", { title: string; series: SkillSeries[] }> = {
  tmax: {
    title: "Maximum temperature",
    series: [
      { key: "raw", label: "Raw ECMWF", values: [-0.01, -0.09, -0.18, -0.57] },
      { key: "bc", label: "Bias-corrected ECMWF", values: [0.472, 0.33, 0.201, 0.003] },
      { key: "ridge", label: "Ridge MOS", values: [0.553, 0.376, 0.289, 0.24] },
      { key: "unseen", label: "MeghDristi at unseen places", values: [0.605, 0.437, 0.337, 0.256] },
      { key: "ml", label: "MeghDristi", values: [0.651, 0.511, 0.401, 0.324] },
    ],
  },
  tmin: {
    title: "Minimum temperature",
    series: [
      { key: "raw", label: "Raw ECMWF", values: [-0.09, -0.14, -0.2, -0.22] },
      { key: "bc", label: "Bias-corrected ECMWF", values: [0.529, 0.456, 0.385, 0.307] },
      { key: "ridge", label: "Ridge MOS", values: [0.584, 0.433, 0.376, 0.343] },
      { key: "unseen", label: "MeghDristi at unseen places", values: [0.608, 0.457, 0.354, 0.293] },
      { key: "ml", label: "MeghDristi", values: [0.684, 0.571, 0.48, 0.405] },
    ],
  },
  rain: {
    title: "Daily rainfall",
    series: [
      { key: "raw", label: "Raw ECMWF", values: [0.112, -0.036, -0.09, -0.121] },
      { key: "bc", label: "Bias-corrected ECMWF", values: [0.13, -0.017, -0.067, -0.101] },
      { key: "ridge", label: "Ridge MOS", values: [0.212, 0.131, 0.086, 0.042] },
      { key: "unseen", label: "MeghDristi at unseen places", values: [0.192, 0.134, 0.091, 0.052] },
      { key: "ml", label: "MeghDristi", values: [0.223, 0.164, 0.118, 0.069] },
    ],
  },
};

/** reports/explain.md, day 3, unseen locations: cut in RMSE against raw ECMWF, per cent. */
export const REGION_GAINS = [
  { region: "West coast and Ghats", tmax: 44, tmin: 50, rain: 13 },
  { region: "Northeast India", tmax: 38, tmin: 47, rain: 6 },
  { region: "Peninsular interior", tmax: 42, tmin: 40, rain: 3 },
  { region: "Northwest India", tmax: 11, tmin: 25, rain: 9 },
  { region: "Gangetic plain and West Bengal", tmax: 22, tmin: 4, rain: 9 },
  { region: "Central India", tmax: 16, tmin: 11, rain: 11 },
] as const;

/** reports/explain.md, "What the model uses", day 3, share of mean absolute tree contribution, per cent. */
export const INPUT_GROUPS = [
  { key: "target", label: "ECMWF forecast of the same variable" },
  { key: "other", label: "Other ECMWF variables" },
  { key: "terrain", label: "Terrain" },
  { key: "land", label: "Land cover" },
  { key: "season", label: "Season and local climate" },
] as const;
export const INPUT_SHARES = [
  { target: "Maximum temperature", values: [30, 21, 20, 10, 18] },
  { target: "Minimum temperature", values: [29, 13, 22, 14, 22] },
  { target: "Rainfall", values: [28, 40, 8, 9, 15] },
] as const;

/** reports/quantiles.md, maximum temperature, seen locations, share of observations inside the central 80% band. */
export const COVERAGE = {
  target: [80, 80, 80, 80],
  raw: [72, 69, 67, 67],
  calibrated: [80, 78, 77, 77],
  /** Mean width of the 80% band (deg C): calibrated model against a climatological band. */
  widthModel: [3.42, 3.93, 4.13, 4.29],
  widthClimatology: [5.07, 5.06, 5.05, 5.05],
} as const;

/** reports/trends_imd_notes.md: days at or above 150 mm per year summed over central India cells, by decade. */
export const HEAVY_RAIN_DECADES = [
  { label: "1950s", value: 155 },
  { label: "1960s", value: 170 },
  { label: "1970s", value: 232 },
  { label: "1980s", value: 282 },
  { label: "1990s", value: 265 },
  { label: "2000s", value: 333 },
  { label: "2010s", value: 255 },
  { label: "2020s*", value: 281 },
] as const;

/** reports/trends_imd.md: 50-year return level of the wettest day, 1991-2025 over 1951-1990, ratio with 95% interval. */
export const RETURN_LEVELS = [
  { region: "Peninsular interior", ratio: 1.13, lo: 1.03, hi: 1.23 },
  { region: "West coast and Ghats", ratio: 1.11, lo: 1.02, hi: 1.19 },
  { region: "Northwest India", ratio: 1.08, lo: 0.98, hi: 1.18 },
  { region: "Central India", ratio: 1.01, lo: 0.96, hi: 1.08 },
  { region: "Gangetic plain and West Bengal", ratio: 0.99, lo: 0.91, hi: 1.08 },
  { region: "Northeast India", ratio: 0.92, lo: 0.86, hi: 0.99 },
] as const;

// reports/risk.md, day 1, "possible or higher" against raw ECMWF.
export const RISK_SCORES = [
  { hazard: "Heat wave", events: 320, levels: "38% / 55%", raw: "55% / 78%" },
  { hazard: "Cold wave", events: 147, levels: "65% / 43%", raw: "15% / 49%" },
  { hazard: "Heavy rain", events: 563, levels: "44% / 74%", raw: "17% / 64%" },
] as const;

// reports/monsoon.md: all-India June-September rainfall against Nino-3.4, 21-year windows centred on 1961..2015.
export const ENSO_RUNNING = [
  -0.64, -0.68, -0.7, -0.71, -0.74, -0.73, -0.7, -0.71, -0.72, -0.71, -0.71,
  -0.77, -0.74, -0.75, -0.7, -0.66, -0.69, -0.74, -0.73, -0.7, -0.69, -0.69,
  -0.63, -0.58, -0.62, -0.55, -0.49, -0.5, -0.42, -0.38, -0.38, -0.42, -0.36,
  -0.41, -0.41, -0.43, -0.45, -0.36, -0.23, -0.29, -0.35, -0.35, -0.36, -0.38,
  -0.51, -0.5, -0.5, -0.62, -0.53, -0.61, -0.67, -0.69, -0.67, -0.65, -0.65,
] as const;

export const MONSOON_REGIONS = [
  { name: "All India", nino: "-0.57", dmi: "+0.16", explained: "35%" },
  { name: "R1 Western Himalaya", nino: "-0.07", dmi: "+0.01", explained: "1%" },
  { name: "R2 Dry northwest", nino: "-0.42", dmi: "+0.19", explained: "18%" },
  { name: "R3 Central core", nino: "-0.48", dmi: "+0.17", explained: "23%" },
  { name: "R4 Wet and steady", nino: "-0.30", dmi: "+0.02", explained: "11%" },
  { name: "R5 Southern peninsula", nino: "-0.46", dmi: "-0.02", explained: "27%" },
] as const;
