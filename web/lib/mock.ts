// Deterministic placeholder fields so the UI can be built before the models exist (blueprint §5.2, Day 13-14).
// Everything served from here is flagged isMock and must never be presented as a real forecast.
import cellsJson from "@/data/cells.json";
import { CellsSchema, type Grid } from "./schema";
import { riskOfProduct, type RiskProduct } from "./risk";
import { VARIABLE_META, type ProductId, type VariableId } from "./variables";

export const cells = CellsSchema.parse(cellsJson);

export const MOCK_ISSUE = "2000-01-01T00:00:00Z";

function field(variable: VariableId, lat: number, lon: number, lead: number): number {
  const drift = lead * 0.3;
  switch (variable) {
    case "tmax":
      return 44 - 0.6 * (lat - 10) + 2.5 * Math.sin(0.35 * lon + drift) + 1.5 * Math.cos(0.5 * lat);
    case "tmin":
      return 33 - 0.8 * (lat - 8) + 1.5 * Math.sin(0.3 * lon + drift);
    case "rain": {
      const w = Math.sin(0.5 * lat + 0.2 * lead) * Math.cos(0.4 * lon - 0.1 * lead);
      return Math.max(0, w) ** 2 * 90 * (lat < 24 ? 1 : 0.5);
    }
    case "rh":
      return 55 + 30 * Math.cos(0.25 * lat + 0.2 * lon + 0.15 * lead);
    case "wind":
      return 3 + 4 * Math.abs(Math.sin(0.3 * lat + 0.2 * lon + drift));
    case "mslp":
      return 1008 + 6 * Math.sin(0.2 * lat + 0.3 * lon + 0.2 * lead);
  }
}

/** Raw-NWP stand-in: the same field with a small systematic bias, so the product toggle visibly differs. */
function productAdjust(variable: VariableId, product: ProductId | "ml_mean", v: number): number {
  if (product === "ml_p50" || product === "ml_mean") return v;
  if (variable === "rain") return v * 1.25;
  if (variable === "tmax" || variable === "tmin") return v + 0.9;
  return v;
}

/** Placeholder risk level 0-3, only so the risk views can be built and looked at. */
function riskLevel(variable: VariableId, lat: number, lon: number, lead: number): number {
  if (variable === "tmin") return lat > 30 ? 2 : lat > 27 ? 1 : 0;
  const v = field(variable, lat, lon, lead);
  const [a, b, c] = variable === "rain" ? [40, 64.5, 80] : [40, 42, 44];
  return v >= c ? 3 : v >= b ? 2 : v >= a ? 1 : 0;
}

export function mockGrid(variable: VariableId, lead: number, product: ProductId | "ml_mean" | RiskProduct): Grid {
  const meta = VARIABLE_META[variable];
  const values = new Array<number>(cells.count);
  for (let i = 0; i < cells.count; i++) {
    const v = riskOfProduct(product)
      ? riskLevel(variable, cells.lat[i], cells.lon[i], lead)
      : productAdjust(variable, product as ProductId | "ml_mean", field(variable, cells.lat[i], cells.lon[i], lead));
    values[i] = Math.round(v / meta.scale);
  }
  return {
    issue: MOCK_ISSUE,
    variable,
    lead,
    product,
    unit: meta.unit,
    scale: meta.scale,
    offset: 0,
    isMock: true,
    values,
  };
}
