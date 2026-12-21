import { legendGradient } from "@/lib/colors";
import type { VariableMeta } from "@/lib/variables";

export function Legend({ meta }: { meta: VariableMeta }) {
  const [lo, hi] = meta.domain;
  return (
    <div className="absolute bottom-6 left-4 z-10 w-64 rounded-lg bg-black/70 p-3 text-xs text-white backdrop-blur">
      <div className="mb-1.5 font-medium">
        {meta.label} ({meta.unit})
      </div>
      <div className="h-2.5 w-full rounded-sm" style={{ background: legendGradient(meta) }} />
      <div className="mt-1 flex justify-between text-white/70">
        <span>{lo}</span>
        <span>{hi}</span>
      </div>
      <p className="mt-2 text-[10px] leading-snug text-white/50">
        Boundaries: DataMeet community data (CC0, CC BY 2.5 India), not Survey of India data; for orientation only.
        Weather: ECMWF IFS open data via{" "}
        <a href="https://open-meteo.com/" className="underline" target="_blank" rel="noreferrer">
          Open-Meteo.com
        </a>{" "}
        (CC BY 4.0).
      </p>
    </div>
  );
}
