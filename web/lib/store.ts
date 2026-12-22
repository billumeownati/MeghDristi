import { create } from "zustand";
import { isRisk, RISKS, type RiskId } from "./risk";
import { isProduct, isVariable, LEADS, type ProductId, type VariableId } from "./variables";

/** A place or spot the user picked. `fly` asks the map to move there once; it is not part of the link. */
export interface SelectedPoint {
  lat: number;
  lon: number;
  name: string | null;
  fly: boolean;
}

export interface MapView {
  longitude: number;
  latitude: number;
  zoom: number;
}

/** What the map shows when you arrive, and what the logo brings you back to. */
export const HOME = { variable: "tmax", lead: 1, product: "ml_p50", risk: null, playing: false, point: null } as const;

interface MapState {
  variable: VariableId;
  lead: number;
  product: ProductId;
  /** When set, the map shows this hazard's risk levels; `variable` is then the one it is read from. */
  risk: RiskId | null;
  playing: boolean;
  point: SelectedPoint | null;
  /** Where the map was last left; null means the whole country. */
  view: MapView | null;
  /** Goes up each time the logo is pressed, so that a map on screen can fly back. */
  homeCount: number;
  set: (patch: Partial<Omit<MapState, "set" | "goHome">>) => void;
  goHome: () => void;
}

export const useMapStore = create<MapState>((set) => ({
  ...HOME,
  view: null,
  homeCount: 0,
  set: (patch) => set(patch),
  goHome: () => set((s) => ({ ...HOME, view: null, homeCount: s.homeCount + 1 })),
}));

type LinkState = Pick<MapState, "variable" | "lead" | "product" | "risk" | "point">;

/** Read ?var=&lead=&product=&lat=&lon=&name= into a store patch, ignoring anything invalid. */
export function stateFromSearch(search: string): Partial<LinkState> {
  const p = new URLSearchParams(search);
  const out: Partial<LinkState> = {};
  const v = p.get("var");
  const leadText = p.get("lead");
  const l = leadText === null || leadText === "" ? NaN : Number(leadText); // Number(null) is 0, which is now "Today"
  const prod = p.get("product");
  if (v && isVariable(v)) out.variable = v;
  if ((LEADS as readonly number[]).includes(l)) out.lead = l;
  if (prod && isProduct(prod)) out.product = prod;
  const risk = p.get("risk");
  if (risk && isRisk(risk)) {
    out.risk = risk;
    out.variable = RISKS[risk].variable;
  }
  const latText = p.get("lat");
  const lonText = p.get("lon");
  const lat = Number(latText);
  const lon = Number(lonText);
  if (latText && lonText && Number.isFinite(lat) && Number.isFinite(lon) && lat >= 5 && lat <= 38 && lon >= 66 && lon <= 100) {
    out.point = { lat, lon, name: p.get("name")?.slice(0, 80) || null, fly: true };
  }
  return out;
}

/** The query string for a view, empty for the home view so that its address stays plain. */
export function searchFromState(s: LinkState): string {
  if (s.variable === HOME.variable && s.lead === HOME.lead && s.product === HOME.product && !s.risk && !s.point) return "";
  let out = `?var=${s.variable}&lead=${s.lead}&product=${s.product}`;
  if (s.risk) out += `&risk=${s.risk}`;
  if (s.point) {
    out += `&lat=${s.point.lat}&lon=${s.point.lon}`;
    if (s.point.name) out += `&name=${encodeURIComponent(s.point.name)}`;
  }
  return out;
}
