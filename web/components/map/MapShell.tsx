"use client";

import dynamic from "next/dynamic";
import { Providers } from "@/components/Providers";

// MapLibre needs WebGL and `window`, so the map is client-only.
const ForecastMap = dynamic(() => import("./ForecastMap"), {
  ssr: false,
  loading: () => <div className="grid h-full place-items-center bg-sea text-sm text-muted">Loading map…</div>,
});

export function MapShell() {
  return (
    <Providers>
      <ForecastMap />
    </Providers>
  );
}
