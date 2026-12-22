// The three risk layers written by the daily job (src/meghdristi/risk.py): per cell and day a level 0-3.
import { TODAY, type VariableId } from "./variables";

export const RISK_IDS = ["heat", "cold", "rain"] as const;
export type RiskId = (typeof RISK_IDS)[number];
export const RISK_PRODUCTS = ["risk_heat", "risk_cold", "risk_rain"] as const;
export type RiskProduct = (typeof RISK_PRODUCTS)[number];

export interface RiskMeta {
  id: RiskId;
  label: string;
  /** The forecast variable the level is read from; its layers and point rows carry this risk. */
  variable: VariableId;
  product: RiskProduct;
  /** Colours of levels 1-3. Deliberately not IMD's yellow/orange/red: this is not an official warning. */
  colors: [string, string, string];
  criterion: string;
}

export const RISKS: Record<RiskId, RiskMeta> = {
  heat: {
    id: "heat",
    label: "Heat wave",
    variable: "tmax",
    product: "risk_heat",
    colors: ["#f9b4a0", "#e4593b", "#8f1d12"],
    criterion: "Max temperature 40 °C or more (coast 37 °C) and 4.5 °C above normal, or 45 °C or more.",
  },
  cold: {
    id: "cold",
    label: "Cold wave",
    variable: "tmin",
    product: "risk_cold",
    colors: ["#a9c9f5", "#4a83d9", "#1c3f8f"],
    criterion: "Min temperature 10 °C or less (coast 15 °C) and 4.5 °C below normal, or 4 °C or less.",
  },
  rain: {
    id: "rain",
    label: "Heavy rain",
    variable: "rain",
    product: "risk_rain",
    colors: ["#c3b5ea", "#8a6fd1", "#4a2a94"],
    criterion: "64.5 mm or more in a day.",
  },
};

export const LEVEL_LABEL = ["Unlikely", "Possible", "Likely", "Very likely"] as const;
export const LEVEL_RANGE = ["under 10%", "10–50%", "50–90%", "90% or more"] as const;
/** Level 0: a faint tint, so "unlikely" still looks different from land with no forecast. */
export const UNLIKELY_RGBA: [number, number, number, number] = [110, 160, 135, 60];

export function isRisk(v: string): v is RiskId {
  return (RISK_IDS as readonly string[]).includes(v);
}

export function riskOfProduct(product: string): RiskMeta | null {
  return Object.values(RISKS).find((r) => r.product === product) ?? null;
}

/** Risk layers exist from tomorrow on: today has no forecast range. */
export function riskLeads(leads: readonly number[]): number[] {
  return leads.filter((l) => l !== TODAY);
}

/** The hazard most likely to matter in the month of the forecast (India: winter cold, pre-monsoon heat, monsoon rain). */
export function seasonalRisk(issueIso: string | undefined, available: readonly RiskId[]): RiskId {
  const month = issueIso ? new Date(Date.parse(issueIso) + 5.5 * 3600 * 1000).getUTCMonth() + 1 : 1;
  const wanted: RiskId = month >= 3 && month <= 6 ? "heat" : month >= 7 && month <= 10 ? "rain" : "cold";
  return available.includes(wanted) ? wanted : available[0];
}
