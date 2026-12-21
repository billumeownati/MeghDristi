import { create } from "zustand";
import { isProduct, isVariable, LEADS, type ProductId, type VariableId } from "./variables";

/** A place or spot the user picked. `fly` asks the map to move there once; it is not part of the link. */
export interface SelectedPoint {
  lat: number;
  lon: number;
  name: string | null;
  fly: boolean;
}

interface MapState {
  variable: VariableId;
  lead: number;
  product: ProductId;
  playing: boolean;
  point: SelectedPoint | null;
  set: (patch: Partial<Omit<MapState, "set">>) => void;
}

export const useMapStore = create<MapState>((set) => ({
  variable: "tmax",
  lead: 1,
  product: "ml_p50",
  playing: false,
  point: null,
  set: (patch) => set(patch),
}));

type LinkState = Pick<MapState, "variable" | "lead" | "product" | "point">;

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
  const latText = p.get("lat");
  const lonText = p.get("lon");
  const lat = Number(latText);
  const lon = Number(lonText);
  if (latText && lonText && Number.isFinite(lat) && Number.isFinite(lon) && lat >= 5 && lat <= 38 && lon >= 66 && lon <= 100) {
    out.point = { lat, lon, name: p.get("name")?.slice(0, 80) || null, fly: true };
  }
  return out;
}

export function searchFromState(s: LinkState): string {
  let out = `?var=${s.variable}&lead=${s.lead}&product=${s.product}`;
  if (s.point) {
    out += `&lat=${s.point.lat}&lon=${s.point.lon}`;
    if (s.point.name) out += `&name=${encodeURIComponent(s.point.name)}`;
  }
  return out;
}
