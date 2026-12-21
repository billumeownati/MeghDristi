export const VARIABLES = ["tmax", "tmin", "rain", "rh", "wind", "mslp"] as const;
export type VariableId = (typeof VARIABLES)[number];

export const PRODUCTS = ["ml_p50", "ecmwf_raw"] as const;
export type ProductId = (typeof PRODUCTS)[number];

export const LEADS = [1, 2, 3, 4, 5, 6, 7] as const;

export interface VariableMeta {
  id: VariableId;
  label: string;
  /** Short name for the variable buttons. */
  short: string;
  unit: string;
  /** Colour-scale domain in physical units. */
  domain: [number, number];
  /** Colour stops, low to high. Sequential ColorBrewer / perceptual maps, colour-blind safe. */
  stops: string[];
  /** Spread the colour scale with a sqrt for zero-heavy variables such as rain. */
  sqrt?: boolean;
  /** Int16 packing: raw = round(value / scale). */
  scale: number;
}

// Colour scales are made for a dark map: low values stay dim or cool, high values get brighter or hotter.
// Temperature uses one palette for both variables so a colour means the same thing on either map.
const TEMPERATURE_STOPS = ["#2b4c9b", "#3f8fc9", "#8fd1d6", "#f3f0b0", "#f6b95b", "#e8693a", "#a3122f"];

export const VARIABLE_META: Record<VariableId, VariableMeta> = {
  tmax: {
    id: "tmax",
    label: "Max temperature",
    short: "Max temp",
    unit: "°C",
    domain: [10, 46],
    stops: TEMPERATURE_STOPS,
    scale: 0.01,
  },
  tmin: {
    id: "tmin",
    label: "Min temperature",
    short: "Min temp",
    unit: "°C",
    domain: [0, 36],
    stops: TEMPERATURE_STOPS,
    scale: 0.01,
  },
  rain: {
    id: "rain",
    label: "Rainfall",
    short: "Rain",
    unit: "mm/day",
    domain: [0, 100],
    stops: ["#18365f", "#21649f", "#2aa5b8", "#8fd45f", "#f4d03f", "#ee6a2f", "#b0125b"],
    sqrt: true,
    scale: 0.1,
  },
  rh: {
    id: "rh",
    label: "Relative humidity",
    short: "Humidity",
    unit: "%",
    domain: [10, 100],
    stops: ["#b07a3b", "#d9b36c", "#efe2b8", "#7cc6bd", "#1f8a8a", "#0b4f6c"],
    scale: 0.1,
  },
  wind: {
    id: "wind",
    label: "10 m wind speed",
    short: "Wind",
    unit: "m/s",
    domain: [0, 15],
    stops: ["#1a2440", "#2b5f9e", "#22a6a6", "#9bd96a", "#f7f5a6"],
    scale: 0.01,
  },
  mslp: {
    id: "mslp",
    label: "Sea-level pressure",
    short: "Pressure",
    unit: "hPa",
    domain: [990, 1020],
    stops: ["#2b6cb0", "#9cc3e6", "#f1f0ec", "#eba57d", "#b2182b"],
    scale: 0.1,
  },
};

export function isVariable(v: string): v is VariableId {
  return (VARIABLES as readonly string[]).includes(v);
}
export function isProduct(v: string): v is ProductId {
  return (PRODUCTS as readonly string[]).includes(v);
}
