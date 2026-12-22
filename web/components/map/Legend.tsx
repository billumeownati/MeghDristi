"use client";

import { issueLabel } from "@/lib/dates";
import { legendGradient, legendTicks } from "@/lib/colors";
import { LEVEL_LABEL, LEVEL_RANGE, RISKS, UNLIKELY_RGBA, type RiskMeta } from "@/lib/risk";
import { useMapStore } from "@/lib/store";
import { useGrid } from "@/lib/use-grid";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import type { VariableMeta } from "@/lib/variables";
import { CARD } from "./parts";

/** Legend of a risk layer: what the colours mean, the criterion, and whether anything is flagged at all. */
function RiskScale({ risk, bare }: { risk: RiskMeta; bare: boolean }) {
  const grid = useGrid().data;
  const nothing = grid?.product === risk.product && !grid.values.some((v) => v !== grid.missing && v * grid.scale + grid.offset >= 0.5);
  const unlikely = `rgba(${UNLIKELY_RGBA[0]}, ${UNLIKELY_RGBA[1]}, ${UNLIKELY_RGBA[2]}, ${UNLIKELY_RGBA[3] / 255})`;
  return (
    <>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold">{risk.label}</span>
        <span className="text-xs text-muted">chance on this day</span>
      </div>
      <ul className="grid grid-cols-4 gap-1 text-xs leading-tight">
        {LEVEL_LABEL.map((label, level) => (
          <li key={label}>
            <span className="mb-1 block h-2.5 rounded-full ring-1 ring-black/10" style={{ background: level === 0 ? unlikely : risk.colors[level - 1] }} />
            <span className="block font-medium">{label}</span>
            <span className="block text-muted">{LEVEL_RANGE[level]}</span>
          </li>
        ))}
      </ul>
      {nothing && <p className="mt-2 text-xs font-medium">No place reaches this in the forecast for this day.</p>}
      {!bare && <p className="mt-1.5 text-xs leading-snug text-muted">{risk.criterion}</p>}
      {risk.id === "rain" && <p className="mt-1.5 text-xs leading-snug text-muted">Heavy rain is hard to pin down: it rarely rises above “Possible”.</p>}
    </>
  );
}

export function Legend({ meta, bare = false }: { meta: VariableMeta; bare?: boolean }) {
  const { product } = useEffectiveProduct();
  const risk = useMapStore((s) => s.risk);
  const latest = useLatest().data;
  const temperature = meta.id === "tmax" || meta.id === "tmin";
  const issued = issueLabel(latest?.issue);
  return (
    <div className={bare ? "text-ink" : `rounded-xl p-3.5 text-ink ${CARD}`}>
      {risk ? (
        <RiskScale risk={RISKS[risk]} bare={bare} />
      ) : (
        <>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold">{meta.label}</span>
        <span className="text-xs text-muted">{meta.unit}</span>
      </div>
      <div className="h-2.5 w-full rounded-full ring-1 ring-black/10" style={{ background: legendGradient(meta) }} />
      <div className="relative mt-1 h-4 text-xs tabular-nums text-muted">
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
        </>
      )}
      {!risk && temperature && product === "ml_p50" && (
        // Short screens give the room to the controls above; the phone dock always says it.
        <p className={`mt-1.5 text-xs leading-snug text-muted ${bare ? "" : "[@media(max-height:760px)]:hidden"}`}>
          {bare
            ? "Grey: mountains, not corrected."
            : "Grey: mountains above 1,000 m, where we do not correct temperatures. “Before correction” shows them."}
        </p>
      )}
      {!bare && issued && (
        <p className="mt-2 border-t border-line pt-2 text-xs text-muted">
          Forecast of {issued}
        </p>
      )}
      <details className="group mt-1.5 text-xs text-muted">
        <summary className="cursor-pointer select-none list-none text-muted transition hover:text-ink">
          <span className="inline-block transition-transform group-open:rotate-90">›</span>{" "}
          {bare && issued ? `Forecast of ${issued} · Details` : "Data & credits"}
        </summary>
        <p className="mt-1.5 leading-snug">
          {bare && risk ? `${RISKS[risk].criterion} ` : ""}
          Boundaries: Survey of India, via the National Water Data Portal; for orientation only. Weather: European weather
          centre (ECMWF) open data via{" "}
          <a href="https://open-meteo.com/" className="underline underline-offset-2 hover:text-ink" target="_blank" rel="noreferrer">
            Open-Meteo.com
          </a>{" "}
          (CC BY 4.0). Our model learns from India Meteorological Department measurements.
          {latest && !latest.isMock ? ` Model version: ${latest.modelVersion}.` : ""}
        </p>
      </details>
    </div>
  );
}
