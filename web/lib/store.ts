import { create } from "zustand";
import { isProduct, isVariable, LEADS, type ProductId, type VariableId } from "./variables";

interface MapState {
  variable: VariableId;
  lead: number;
  product: ProductId;
  playing: boolean;
  set: (patch: Partial<Omit<MapState, "set">>) => void;
}

export const useMapStore = create<MapState>((set) => ({
  variable: "tmax",
  lead: 1,
  product: "ml_p50",
  playing: false,
  set: (patch) => set(patch),
}));

/** Read ?var=&lead=&product= into a store patch, ignoring anything invalid. */
export function stateFromSearch(search: string): Partial<Pick<MapState, "variable" | "lead" | "product">> {
  const p = new URLSearchParams(search);
  const out: Partial<Pick<MapState, "variable" | "lead" | "product">> = {};
  const v = p.get("var");
  const l = Number(p.get("lead"));
  const prod = p.get("product");
  if (v && isVariable(v)) out.variable = v;
  if ((LEADS as readonly number[]).includes(l)) out.lead = l;
  if (prod && isProduct(prod)) out.product = prod;
  return out;
}

export function searchFromState(s: Pick<MapState, "variable" | "lead" | "product">): string {
  return `?var=${s.variable}&lead=${s.lead}&product=${s.product}`;
}
