"use client";

import { useEffect, useState, type ReactNode } from "react";
import { dateLong, dayNumber, leadDate, weekdayShort } from "@/lib/dates";
import { legendGradient } from "@/lib/colors";
import { searchFromState, stateFromSearch, useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import { LEADS, PRODUCTS, VARIABLES, VARIABLE_META } from "@/lib/variables";
import Link from "next/link";
import { LogoMark } from "@/components/Logo";
import { ThemeToggle } from "@/components/theme";
import { SearchBox } from "./SearchBox";

const PRODUCT_LABEL = { ml_p50: "MeghDristi", ecmwf_raw: "Raw ECMWF" } as const;
const PRODUCT_NOTE = {
  ml_p50: "ECMWF forecast corrected by a machine-learning model trained on IMD observations.",
  ecmwf_raw: "The ECMWF forecast as issued, with no correction.",
} as const;

const SECTION = "mb-2 block text-xs font-medium text-muted";
const CARD = "rounded-xl bg-surface shadow-[0_1px_2px_rgba(60,64,67,0.3),0_2px_6px_2px_rgba(60,64,67,0.15)]";

/** The left column: the controls panel, with whatever is passed as children (the legend) pinned below it. */
export function Controls({ loading, children }: { loading: boolean; children?: ReactNode }) {
  const { variable, lead, playing, set } = useMapStore();
  const { product, available } = useEffectiveProduct();
  const latest = useLatest().data;
  const isMock = latest?.isMock === true; // until the issue loads, show the real-forecast wording, not "placeholder"
  // On a phone the panel starts folded so the map is visible (this component only runs in the browser).
  const [collapsed, setCollapsed] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  const day = leadDate(latest?.issue, lead);

  // URL <-> state: every view is a shareable link. Read once on mount, then keep the address bar in sync.
  // Apply the incoming link first, then subscribe: the subscription only fires on later changes, so it can
  // never overwrite the link with default state during startup.
  useEffect(() => {
    set(stateFromSearch(window.location.search));
    return useMapStore.subscribe((s) => {
      const next = searchFromState(s);
      if (window.location.search !== next) window.history.replaceState(null, "", next);
    });
  }, [set]);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      const cur = useMapStore.getState().lead;
      set({ lead: cur >= LEADS[LEADS.length - 1] ? LEADS[0] : cur + 1 });
    }, 1300);
    return () => clearInterval(id);
  }, [playing, set]);

  return (
    <>
      <div className="absolute inset-x-0 top-0 z-20 flex h-9 items-center justify-center gap-2.5 border-b border-line bg-surface/95 pl-3 pr-28 text-xs text-muted">
        <span className="shrink-0 rounded border border-warn-ink/40 bg-warn-soft px-1.5 py-px text-[11px] font-medium text-warn-ink">
          {isMock ? "Placeholder" : "Experimental"}
        </span>
        <span className="truncate">
          {isMock
            ? "Synthetic fields for building the interface, not forecasts. For official warnings see IMD."
            : "Research forecast, not an official warning. For official warnings see IMD."}
        </span>
        <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1">
          <Link href="/research" className="rounded-full px-2 py-1 text-xs font-medium text-accent hover:underline">
            Research
          </Link>
          <ThemeToggle />
        </div>
      </div>

      <div className="pointer-events-none absolute bottom-4 left-3 top-12 z-10 flex w-[min(20rem,calc(100vw-1.5rem))] flex-col justify-between gap-3">
        <aside className={`pointer-events-auto relative min-h-0 overflow-y-auto p-4 text-ink ${CARD}`}>
          <div className="flex items-center gap-3">
            <LogoMark size={36} idPrefix="ctl" className="shrink-0" />
            <div className="min-w-0 flex-1">
              <h1 className="text-[17px] font-semibold leading-tight tracking-tight">MeghDristi</h1>
              <p className="truncate text-xs text-muted">मेघदृष्टि · India weather &amp; risk map</p>
            </div>
            <button
              type="button"
              aria-expanded={!collapsed}
              aria-label={collapsed ? "Show controls" : "Hide controls"}
              onClick={() => setCollapsed((c) => !c)}
              className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-muted transition hover:bg-paper hover:text-ink"
            >
              <svg viewBox="0 0 20 20" className={`h-4 w-4 transition-transform ${collapsed ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m5 12 5-5 5 5" />
              </svg>
            </button>
          </div>

          <div className={collapsed ? "hidden" : "mt-4"}>
            <SearchBox />

            <span className={SECTION} id="variable-label">
              Show
            </span>
            <div role="group" aria-labelledby="variable-label" className="mb-5 grid grid-cols-3 gap-1.5">
              {VARIABLES.map((v) => {
                const m = VARIABLE_META[v];
                const on = v === variable;
                return (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={on}
                    onClick={() => set({ variable: v })}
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

            <div className="mb-2 flex items-center justify-between">
              <span className={`${SECTION} mb-0`} id="day-label">
                Forecast day
              </span>
              <button
                type="button"
                onClick={() => set({ playing: !playing })}
                aria-label={playing ? "Pause animation" : "Play animation"}
                className="flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-accent transition hover:bg-accent-soft"
              >
                <svg viewBox="0 0 12 12" className="h-3 w-3" fill="currentColor" aria-hidden="true">
                  {playing ? <path d="M3 2h2v8H3zM7 2h2v8H7z" /> : <path d="M3 1.8v8.4L10 6z" />}
                </svg>
                {playing ? "Pause" : "Play"}
              </button>
            </div>
            <div role="group" aria-labelledby="day-label" className="grid grid-cols-7 gap-1">
              {LEADS.map((l) => {
                const d = leadDate(latest?.issue, l);
                const on = l === lead;
                return (
                  <button
                    key={l}
                    type="button"
                    aria-pressed={on}
                    aria-label={d ? dateLong(d) : `Day ${l}`}
                    onClick={() => set({ lead: l, playing: false })}
                    className={`rounded-lg py-1.5 text-center leading-tight transition ${
                      on ? "bg-accent text-on-accent" : "text-ink hover:bg-paper"
                    }`}
                  >
                    <span className={`block text-[10px] ${on ? "text-on-accent/80" : "text-muted"}`}>{d ? weekdayShort(d) : "Day"}</span>
                    <span className="block text-sm font-semibold tabular-nums">{d ? dayNumber(d) : l}</span>
                  </button>
                );
              })}
            </div>
            <p className="mb-5 mt-2 text-xs text-muted">
              {day ? `${dateLong(day)} · ` : ""}day {lead} ahead
            </p>

            <span className={SECTION} id="product-label">
              Forecast
            </span>
            <div role="group" aria-labelledby="product-label" className="grid grid-cols-2 gap-0.5 rounded-lg bg-paper p-0.5 text-sm">
              {PRODUCTS.map((p) => {
                const off = available !== null && !available.includes(p);
                return (
                  <button
                    key={p}
                    type="button"
                    aria-pressed={product === p}
                    disabled={off}
                    title={off ? "Not available for this variable yet" : undefined}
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
            <p className="mt-2 text-xs leading-snug text-muted">{PRODUCT_NOTE[product]}</p>

            <Link
              href="/research"
              className="group mt-4 flex items-center justify-between border-t border-line pt-3 text-sm font-medium text-accent"
            >
              <span>How good is it? Read the research</span>
              <span aria-hidden="true" className="transition group-hover:translate-x-0.5">
                →
              </span>
            </Link>
          </div>

          <div className="pointer-events-none absolute inset-x-0 top-0 h-0.5 overflow-hidden rounded-t-xl" aria-hidden="true">
            {loading && <div className="h-0.5 w-1/3 animate-[slide_1.1s_ease-in-out_infinite] bg-accent" />}
          </div>
        </aside>
        <div className="pointer-events-auto shrink-0">{children}</div>
      </div>
    </>
  );
}
