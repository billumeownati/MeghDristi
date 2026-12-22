"use client";

import { useQuery } from "@tanstack/react-query";
import { RISKS } from "./risk";
import { GridSchema } from "./schema";
import { useMapStore } from "./store";
import { useEffectiveProduct, useLatest } from "./use-latest";

/** The layer on the map: the chosen variable's values, or a risk level layer. Shared by the map and the legend. */
export function useGrid() {
  const { variable, lead, risk } = useMapStore();
  const { product } = useEffectiveProduct();
  const expected = useLatest().data?.rainExpected ?? false;
  // For rain, "MeghDristi" means the expected amount; older issues only have the median.
  const forecast = variable === "rain" && product === "ml_p50" && expected ? "ml_mean" : product;
  const layer = risk ? RISKS[risk].product : forecast;
  return useQuery({
    queryKey: ["grid", variable, lead, layer],
    queryFn: async () => {
      const res = await fetch(`/api/grid/${variable}/${lead}?product=${layer}`);
      if (!res.ok) throw new Error(`grid request failed: ${res.status}`);
      return GridSchema.parse(await res.json());
    },
    placeholderData: (prev) => prev,
  });
}
