"use client";

import { issueLabel } from "@/lib/dates";
import { legendGradient, legendTicks } from "@/lib/colors";
import { useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import type { VariableMeta } from "@/lib/variables";

export function Legend({ meta }: { meta: VariableMeta }) {
  const { product } = useEffectiveProduct();
  const hasPoint = useMapStore((s) => s.point !== null);
  const latest = useLatest().data;
  const temperature = meta.id === "tmax" || meta.id === "tmin";
  const issued = issueLabel(latest?.issue);
  return (
    <div className={`rounded-2xl ${hasPoint ? "max-sm:hidden" : ""} border border-white/10 bg-slate-950/70 p-3.5 text-slate-100 shadow-2xl shadow-black/50 backdrop-blur-xl`}>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-[13px] font-semibold">{meta.label}</span>
        <span className="text-[11px] text-slate-400">{meta.unit}</span>
      </div>
      <div className="h-2.5 w-full rounded-full ring-1 ring-white/10" style={{ background: legendGradient(meta) }} />
      <div className="relative mt-1 h-4 text-[10px] tabular-nums text-slate-400">
        {legendTicks(meta).map((t, i, all) => (
          <span
            key={t.at}
            className="absolute"
            style={{ left: `${t.at}%`, transform: i === 0 ? "none" : i === all.length - 1 ? "translateX(-100%)" : "translateX(-50%)" }}
          >
            {t.label}
          </span>
        ))}
      </div>
      {temperature && product === "ml_p50" && (
        <p className="mt-1.5 text-[10.5px] leading-snug text-slate-400">
          Grey: no MeghDristi temperature above 1,000 m (the observations are unreliable there). Raw ECMWF shows it.
        </p>
      )}
      {issued && (
        <p className="mt-2 border-t border-white/10 pt-2 text-[10.5px] text-slate-500">
          Issued {issued}
          {latest && !latest.isMock ? ` · ${latest.modelVersion}` : ""}
        </p>
      )}
      <details className="group mt-1.5 text-[10.5px] text-slate-500">
        <summary className="cursor-pointer select-none list-none text-slate-400 transition hover:text-slate-200">
          <span className="inline-block transition-transform group-open:rotate-90">›</span> Data &amp; credits
        </summary>
        <p className="mt-1.5 leading-snug">
          Boundaries: DataMeet community data (CC0, CC BY 2.5 India), not Survey of India data; for orientation only. Weather: ECMWF IFS open
          data via{" "}
          <a href="https://open-meteo.com/" className="underline decoration-slate-600 underline-offset-2 hover:text-slate-200" target="_blank" rel="noreferrer">
            Open-Meteo.com
          </a>{" "}
          (CC BY 4.0). Observations for training: IMD.
        </p>
      </details>
    </div>
  );
}
