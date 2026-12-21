"use client";

import { useEffect, useState, type ReactNode } from "react";
import { dateLong, dayNumber, leadDate, weekdayShort } from "@/lib/dates";
import { legendGradient } from "@/lib/colors";
import { searchFromState, stateFromSearch, useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import { LEADS, PRODUCTS, VARIABLES, VARIABLE_META } from "@/lib/variables";
import Link from "next/link";
import { LogoMark } from "@/components/Logo";
import { SearchBox } from "./SearchBox";

const PRODUCT_LABEL = { ml_p50: "MeghDristi", ecmwf_raw: "Raw ECMWF" } as const;
const PRODUCT_NOTE = {
  ml_p50: "ECMWF forecast corrected by a machine-learning model trained on IMD observations.",
  ecmwf_raw: "The ECMWF forecast as issued, with no correction.",
} as const;

const SECTION = "mb-1.5 block text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400";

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
      <div className="absolute inset-x-0 top-0 z-20 flex items-center justify-center gap-2 border-b border-amber-300/20 bg-slate-950/80 py-1.5 pl-3 pr-24 text-[11px] text-amber-100/90 backdrop-blur">
        <span className="rounded bg-amber-400/90 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-slate-950">
          {isMock ? "Placeholder" : "Experimental"}
        </span>
        <span className="truncate">
          {isMock
            ? "Synthetic fields for building the interface, not forecasts. For official warnings see IMD."
            : "Research forecast, not an official warning or advisory. For official warnings see IMD."}
        </span>
        <Link
          href="/research"
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full border border-sky-300/30 bg-sky-400/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-200 transition hover:bg-sky-400/20 hover:text-white"
        >
          Research
        </Link>
      </div>

      <div className="pointer-events-none absolute bottom-4 left-3 top-11 z-10 flex w-[min(19.5rem,calc(100vw-1.5rem))] flex-col justify-between gap-3">
      <aside className="pointer-events-auto relative min-h-0 overflow-y-auto rounded-2xl border border-white/10 bg-slate-950/70 p-4 text-slate-100 shadow-2xl shadow-black/50 backdrop-blur-xl">
        <div className="flex items-center gap-3">
          <LogoMark size={38} idPrefix="ctl" className="shrink-0" />
          <div className="min-w-0 flex-1">
            <h1 className="text-[17px] font-semibold leading-tight tracking-tight">MeghDristi</h1>
            <p className="truncate text-xs text-slate-400">मेघदृष्टि · India weather &amp; risk map</p>
          </div>
          <button
            type="button"
            aria-expanded={!collapsed}
            aria-label={collapsed ? "Show controls" : "Hide controls"}
            onClick={() => setCollapsed((c) => !c)}
            className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-slate-400 transition hover:bg-white/10 hover:text-white"
          >
            <svg viewBox="0 0 20 20" className={`h-4 w-4 transition-transform ${collapsed ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m5 12 5-5 5 5" />
            </svg>
          </button>
        </div>

        <div className={collapsed ? "hidden" : "mt-4"}>
          <SearchBox />

          <span className={SECTION} id="variable-label">
            Variable
          </span>
          <div role="group" aria-labelledby="variable-label" className="mb-4 grid grid-cols-3 gap-1.5">
            {VARIABLES.map((v) => {
              const m = VARIABLE_META[v];
              const on = v === variable;
              return (
                <button
                  key={v}
                  type="button"
                  aria-pressed={on}
                  onClick={() => set({ variable: v })}
                  className={`flex flex-col items-center gap-1.5 rounded-xl border px-1 py-2 text-[11px] font-medium transition ${
                    on ? "border-sky-300/60 bg-sky-400/15 text-white" : "border-white/5 bg-white/5 text-slate-300 hover:bg-white/10"
                  }`}
                >
                  <span className="h-1.5 w-8 rounded-full" style={{ background: legendGradient(m) }} />
                  {m.short}
                </button>
              );
            })}
          </div>

          <div className="mb-1.5 flex items-center justify-between">
            <span className={`${SECTION} mb-0`} id="day-label">
              Forecast day
            </span>
            <button
              type="button"
              onClick={() => set({ playing: !playing })}
              aria-label={playing ? "Pause animation" : "Play animation"}
              className="flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] text-sky-200 transition hover:bg-white/10"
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
                    on ? "bg-sky-400 text-slate-950" : "bg-white/5 text-slate-300 hover:bg-white/10"
                  }`}
                >
                  <span className={`block text-[9px] uppercase ${on ? "text-slate-800" : "text-slate-500"}`}>{d ? weekdayShort(d) : "Day"}</span>
                  <span className="block text-sm font-semibold tabular-nums">{d ? dayNumber(d) : l}</span>
                </button>
              );
            })}
          </div>
          <p className="mb-4 mt-1.5 text-xs text-slate-400">
            {day ? `${dateLong(day)} · ` : ""}day {lead} ahead
          </p>

          <span className={SECTION} id="product-label">
            Forecast
          </span>
          <div role="group" aria-labelledby="product-label" className="grid grid-cols-2 gap-1 rounded-xl bg-white/5 p-1 text-sm">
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
                  className={`rounded-lg px-2 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed disabled:opacity-35 ${
                    product === p ? "bg-white text-slate-950 shadow" : "text-slate-300 hover:bg-white/10"
                  }`}
                >
                  {PRODUCT_LABEL[p]}
                </button>
              );
            })}
          </div>
          <p className="mt-2 text-[11px] leading-snug text-slate-500">{PRODUCT_NOTE[product]}</p>

          <Link
            href="/research"
            className="group mt-4 flex items-center justify-between rounded-xl border border-white/10 bg-gradient-to-r from-sky-400/10 to-indigo-400/10 px-3 py-2.5 text-[13px] text-slate-200 transition hover:border-sky-300/40 hover:text-white"
          >
            <span>
              <span className="block font-medium">How good is it?</span>
              <span className="block text-[11px] text-slate-400">Skill, uncertainty and 75 years of rain trends</span>
            </span>
            <span aria-hidden="true" className="text-sky-300 transition group-hover:translate-x-0.5">
              →
            </span>
          </Link>
        </div>

        <div className="pointer-events-none absolute inset-x-4 top-0 h-px overflow-hidden" aria-hidden="true">
          {loading && <div className="h-px w-1/3 animate-[slide_1.1s_ease-in-out_infinite] bg-sky-300" />}
        </div>
      </aside>
      <div className="pointer-events-auto shrink-0">{children}</div>
      </div>
    </>
  );
}
