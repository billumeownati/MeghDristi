"use client";

import dynamic from "next/dynamic";
import { Providers } from "@/components/Providers";

// MapLibre needs WebGL and `window`, so the map is client-only.
const ForecastMap = dynamic(() => import("./ForecastMap"), {
  ssr: false,
  loading: () => <div className="grid h-dvh place-items-center bg-[#0b1220] text-sm text-white/60">Loading map…</div>,
});

export function MapShell() {
  return (
    <Providers>
      <ForecastMap />
    </Providers>
  );
}
