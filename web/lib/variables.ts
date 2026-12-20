export const VARIABLES = ["tmax", "tmin", "rain", "rh", "wind", "mslp"] as const;
export type VariableId = (typeof VARIABLES)[number];

export const PRODUCTS = ["ml_p50", "ecmwf_raw"] as const;
export type ProductId = (typeof PRODUCTS)[number];

export const LEADS = [1, 2, 3, 4, 5, 6, 7] as const;

export interface VariableMeta {
  id: VariableId;
  label: string;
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

export const VARIABLE_META: Record<VariableId, VariableMeta> = {
  tmax: {
    id: "tmax",
    label: "Max temperature",
    unit: "°C",
    domain: [20, 48],
    stops: ["#000004", "#420a68", "#932667", "#dd513a", "#fca50a", "#fcffa4"],
    scale: 0.01,
  },
  tmin: {
    id: "tmin",
    label: "Min temperature",
    unit: "°C",
    domain: [0, 32],
    stops: ["#440154", "#3b528b", "#21908d", "#5dc863", "#fde725"],
    scale: 0.01,
  },
  rain: {
    id: "rain",
    label: "Rainfall",
    unit: "mm/day",
    domain: [0, 100],
    stops: ["#ffffd9", "#c7e9b4", "#41b6c4", "#225ea8", "#081d58"],
    sqrt: true,
    scale: 0.1,
  },
  rh: {
    id: "rh",
    label: "Relative humidity",
    unit: "%",
    domain: [10, 100],
    stops: ["#8c510a", "#d8b365", "#f6e8c3", "#5ab4ac", "#01665e"],
    scale: 0.1,
  },
  wind: {
    id: "wind",
    label: "10 m wind speed",
    unit: "m/s",
    domain: [0, 15],
    stops: ["#fcfbfd", "#bcbddc", "#807dba", "#54278f", "#3f007d"],
    scale: 0.01,
  },
  mslp: {
    id: "mslp",
    label: "Sea-level pressure",
    unit: "hPa",
    domain: [990, 1020],
    stops: ["#2166ac", "#f7f7f7", "#b2182b"],
    scale: 0.1,
  },
};

export function isVariable(v: string): v is VariableId {
  return (VARIABLES as readonly string[]).includes(v);
}
export function isProduct(v: string): v is ProductId {
  return (PRODUCTS as readonly string[]).includes(v);
}
