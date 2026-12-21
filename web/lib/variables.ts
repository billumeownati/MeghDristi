export const VARIABLES = ["tmax", "tmin", "rain", "rh", "wind", "mslp"] as const;
export type VariableId = (typeof VARIABLES)[number];

export const PRODUCTS = ["ml_p50", "ecmwf_raw"] as const;
export type ProductId = (typeof PRODUCTS)[number];

/** Lead 0 is the issue day ("Today"): raw ECMWF only. Leads 1-7 also have the MeghDristi correction. */
export const TODAY = 0;
export const LEADS = [0, 1, 2, 3, 4, 5, 6, 7] as const;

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

// Colour scales are ColorBrewer palettes (familiar from weather maps, colour-blind safe, made for a light map).
// Temperature uses one palette for both variables so a colour means the same thing on either map.
const TEMPERATURE_STOPS = ["#313695", "#4575b4", "#74add1", "#abd9e9", "#fee090", "#fdae61", "#f46d43", "#d73027", "#a50026"];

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
    stops: ["#ffffd9", "#edf8b1", "#c7e9b4", "#7fcdbb", "#41b6c4", "#1d91c0", "#225ea8", "#253494", "#081d58"],
    sqrt: true,
    scale: 0.1,
  },
  rh: {
    id: "rh",
    label: "Relative humidity",
    short: "Humidity",
    unit: "%",
    domain: [10, 100],
    stops: ["#a6611a", "#dfc27d", "#f5f5f5", "#80cdc1", "#018571"],
    scale: 0.1,
  },
  wind: {
    id: "wind",
    label: "10 m wind speed",
    short: "Wind",
    unit: "m/s",
    domain: [0, 15],
    stops: ["#fff7fb", "#d0d1e6", "#a6bddb", "#74a9cf", "#3690c0", "#0570b0", "#034e7b"],
    scale: 0.01,
  },
  mslp: {
    id: "mslp",
    label: "Sea-level pressure",
    short: "Pressure",
    unit: "hPa",
    domain: [990, 1020],
    stops: ["#2166ac", "#67a9cf", "#f7f7f7", "#ef8a62", "#b2182b"],
    scale: 0.1,
  },
};

export function isVariable(v: string): v is VariableId {
  return (VARIABLES as readonly string[]).includes(v);
}
export function isProduct(v: string): v is ProductId {
  return (PRODUCTS as readonly string[]).includes(v);
}
