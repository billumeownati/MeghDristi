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
    <div className={`rounded-xl ${hasPoint ? "max-sm:hidden" : ""} bg-surface p-3.5 text-ink shadow-[0_1px_2px_rgba(60,64,67,0.3),0_2px_6px_2px_rgba(60,64,67,0.15)]`}>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-[13px] font-semibold">{meta.label}</span>
        <span className="text-xs text-muted">{meta.unit}</span>
      </div>
      <div className="h-2.5 w-full rounded-full ring-1 ring-black/10" style={{ background: legendGradient(meta) }} />
      <div className="relative mt-1 h-4 text-[11px] tabular-nums text-muted">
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
        <p className="mt-1.5 text-[11px] leading-snug text-muted">
          Grey: no MeghDristi temperature above 1,000 m (the observations are unreliable there). Raw ECMWF shows it.
        </p>
      )}
      {issued && (
        <p className="mt-2 border-t border-line pt-2 text-[11px] text-muted">
          Issued {issued}
          {latest && !latest.isMock ? ` · ${latest.modelVersion}` : ""}
        </p>
      )}
      <details className="group mt-1.5 text-[11px] text-muted">
        <summary className="cursor-pointer select-none list-none text-muted transition hover:text-ink">
          <span className="inline-block transition-transform group-open:rotate-90">›</span> Data &amp; credits
        </summary>
        <p className="mt-1.5 leading-snug">
          Boundaries: DataMeet community data (CC0, CC BY 2.5 India), not Survey of India data; for orientation only. Weather: ECMWF IFS open
          data via{" "}
          <a href="https://open-meteo.com/" className="underline underline-offset-2 hover:text-ink" target="_blank" rel="noreferrer">
            Open-Meteo.com
          </a>{" "}
          (CC BY 4.0). Observations for training: IMD.
        </p>
      </details>
    </div>
  );
}
