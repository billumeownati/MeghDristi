"use client";

import { dateLong, dayNumber, leadDate, weekdayShort } from "@/lib/dates";
import { legendGradient } from "@/lib/colors";
import { RISKS, riskLeads, seasonalRisk, type RiskId } from "@/lib/risk";
import { useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import { LEADS, PRODUCTS, TODAY, VARIABLES, VARIABLE_META } from "@/lib/variables";

/** Flat, Google-Maps-style elevation for floating cards and buttons. */
export const CARD = "bg-surface shadow-[0_1px_2px_rgba(60,64,67,0.3),0_2px_6px_2px_rgba(60,64,67,0.15)]";

const PRODUCT_LABEL = { ml_p50: "MeghDristi", ecmwf_raw: "Raw ECMWF" } as const;

/** The forecast days the live issue has (the built-in list until it has loaded); risk layers start tomorrow. */
export function useLeads(): readonly number[] {
  const leads = useLatest().data?.leads;
  const risk = useMapStore((s) => s.risk);
  const all = leads && leads.length > 0 ? leads : LEADS;
  return risk ? riskLeads(all) : all;
}

const swatch = (id: RiskId) => `linear-gradient(to right, ${RISKS[id].colors.map((c, i) => `${c} ${i * 33.3}% ${(i + 1) * 33.3}%`).join(", ")})`;

/** Turn a risk layer on (it is read from one variable, which the place panel then shows). */
const showRisk = (id: RiskId) => ({ risk: id, variable: RISKS[id].variable, playing: false });

export function RiskButtons() {
  const { risk, set } = useMapStore();
  const available = useLatest().data?.risks ?? [];
  return (
    <div role="group" aria-label="Risk" className="grid grid-cols-3 gap-1.5">
      {available.map((id) => {
        const on = id === risk;
        return (
          <button
            key={id}
            type="button"
            aria-pressed={on}
            onClick={() => set(on ? { risk: null } : showRisk(id))}
            className={`flex flex-col items-center gap-1.5 rounded-lg border px-1 py-2 text-xs font-medium transition ${
              on ? "border-accent bg-accent-soft text-accent-ink" : "border-line text-ink hover:bg-paper"
            }`}
          >
            <span className="h-1.5 w-8 rounded-full" style={{ background: swatch(id) }} />
            {RISKS[id].label}
          </button>
        );
      })}
    </div>
  );
}

const CHIP = "flex shrink-0 items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-medium shadow-[0_1px_3px_rgba(60,64,67,0.3)]";
const chipState = (on: boolean) => (on ? "border-accent bg-accent-soft text-accent-ink" : "border-transparent bg-surface text-ink");

export function VariableButtons() {
  const { variable, risk, set } = useMapStore();
  return (
    <div role="group" aria-label="Variable" className="grid grid-cols-3 gap-1.5">
      {VARIABLES.map((v) => {
        const m = VARIABLE_META[v];
        const on = !risk && v === variable;
        return (
          <button
            key={v}
            type="button"
            aria-pressed={on}
            onClick={() => set({ variable: v, risk: null })}
            className={`flex flex-col items-center gap-1.5 rounded-lg border px-1 py-2 text-xs font-medium transition ${
              on ? "border-accent bg-accent-soft text-accent-ink" : "border-line text-ink hover:bg-paper"
            }`}
          >
            <span className="h-1.5 w-8 rounded-full" style={{ background: legendGradient(m) }} />
            {m.short}
          </button>
        );
      })}
    </div>
  );
}

/**
 * Phone: one scrolling row of pills under the search bar, like the category chips in Google Maps. "Risk" swaps the row
 * to the three hazards, starting with the one the season makes likely.
 */
export function VariableChips() {
  const { variable, risk, set } = useMapStore();
  const latest = useLatest().data;
  const available = latest?.risks ?? [];
  return (
    <div role="group" aria-label={risk ? "Risk" : "Variable"} className="no-scrollbar -mx-3 flex gap-2 overflow-x-auto px-3 pb-1 pt-0.5">
      {risk ? (
        <>
          <button type="button" aria-label="Back to the forecast values" onClick={() => set({ risk: null })} className={`${CHIP} ${chipState(false)}`}>
            ✕ Risk
          </button>
          {available.map((id) => (
            <button key={id} type="button" aria-pressed={id === risk} onClick={() => set(showRisk(id))} className={`${CHIP} ${chipState(id === risk)}`}>
              <span className="h-2 w-5 rounded-full" style={{ background: swatch(id) }} />
              {RISKS[id].label}
            </button>
          ))}
        </>
      ) : (
        <>
          {available.length > 0 && (
            <button
              type="button"
              onClick={() => set(showRisk(seasonalRisk(latest?.issue, available)))}
              className={`${CHIP} ${chipState(false)}`}
            >
              <span aria-hidden="true">⚠</span> Risk
            </button>
          )}
          {VARIABLES.map((v) => {
            const m = VARIABLE_META[v];
            const on = v === variable;
            return (
              <button key={v} type="button" aria-pressed={on} onClick={() => set({ variable: v })} className={`${CHIP} ${chipState(on)}`}>
                <span className="h-2 w-5 rounded-full" style={{ background: legendGradient(m) }} />
                {m.short}
              </button>
            );
          })}
        </>
      )}
    </div>
  );
}

export function DayChips() {
  const { lead, set } = useMapStore();
  const issue = useLatest().data?.issue;
  const leads = useLeads();
  return (
    <div
      role="group"
      aria-label="Forecast day"
      className="grid gap-1"
      style={{ gridTemplateColumns: `repeat(${leads.length}, minmax(0, 1fr))` }}
    >
      {leads.map((l) => {
        const d = leadDate(issue, l);
        const on = l === lead;
        const top = l === TODAY ? "Today" : d ? weekdayShort(d) : "Day";
        return (
          <button
            key={l}
            type="button"
            aria-pressed={on}
            aria-label={d ? `${dateLong(d)}${l === TODAY ? " (today)" : ""}` : `Day ${l}`}
            onClick={() => set({ lead: l, playing: false })}
            className={`rounded-lg py-1.5 text-center leading-tight transition ${on ? "bg-accent text-on-accent" : "text-ink hover:bg-paper"}`}
          >
            <span className={`block text-[10px] ${on ? "text-on-accent/80" : "text-muted"}`}>{top}</span>
            <span className="block text-sm font-semibold tabular-nums">{d ? dayNumber(d) : l}</span>
          </button>
        );
      })}
    </div>
  );
}

export function ProductToggle() {
  const { lead, set } = useMapStore();
  const { product, available } = useEffectiveProduct();
  return (
    <div role="group" aria-label="Forecast" className="grid grid-cols-2 gap-0.5 rounded-lg bg-paper p-0.5 text-sm">
      {PRODUCTS.map((p) => {
        const off = available !== null && !available.includes(p);
        return (
          <button
            key={p}
            type="button"
            aria-pressed={product === p}
            disabled={off}
            title={off ? (lead === TODAY ? "Today is raw ECMWF only" : "Not available for this variable yet") : undefined}
            onClick={() => set({ product: p })}
            className={`rounded-md px-2 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
              product === p ? "bg-surface text-ink shadow-sm ring-1 ring-line" : "text-muted hover:text-ink"
            }`}
          >
            {PRODUCT_LABEL[p]}
          </button>
        );
      })}
    </div>
  );
}

export function PlayButton({ className = "" }: { className?: string }) {
  const { playing, set } = useMapStore();
  return (
    <button
      type="button"
      onClick={() => set({ playing: !playing })}
      aria-label={playing ? "Pause animation" : "Play animation"}
      className={`flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-accent transition hover:bg-accent-soft ${className}`}
    >
      <svg viewBox="0 0 12 12" className="h-3 w-3" fill="currentColor" aria-hidden="true">
        {playing ? <path d="M3 2h2v8H3zM7 2h2v8H7z" /> : <path d="M3 1.8v8.4L10 6z" />}
      </svg>
      {playing ? "Pause" : "Play"}
    </button>
  );
}
