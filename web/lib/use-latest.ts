"use client";

import { useQuery } from "@tanstack/react-query";
import { ForecastLatestSchema } from "./schema";
import { useMapStore } from "./store";
import { TODAY, type ProductId } from "./variables";

/** Metadata of the live forecast issue (is it real, which products exist for each variable). */
export function useLatest() {
  return useQuery({
    queryKey: ["latest"],
    queryFn: async () => {
      const res = await fetch("/api/forecast/latest");
      if (!res.ok) throw new Error(`latest request failed: ${res.status}`);
      return ForecastLatestSchema.parse(await res.json());
    },
    staleTime: 5 * 60 * 1000,
  });
}

/** The product to draw: the chosen one, or the first that exists for this variable (rh, wind, pressure: raw only). */
export function useEffectiveProduct(): { product: ProductId; available: readonly ProductId[] | null } {
  const { variable, product, lead } = useMapStore();
  const fromIssue = useLatest().data?.productsByVariable[variable] ?? null;
  // Today (lead 0) has no forecast of ours yet: raw ECMWF only.
  const available: readonly ProductId[] | null = lead === TODAY ? ["ecmwf_raw"] : fromIssue;
  const effective = available && available.length > 0 && !available.includes(product) ? available[0] : product;
  return { product: effective, available };
}
