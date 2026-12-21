"use client";

import { useEffect } from "react";
import { searchFromState, stateFromSearch, useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import { SearchBox } from "./SearchBox";
import { LEADS, PRODUCTS, VARIABLES, VARIABLE_META } from "@/lib/variables";

const PRODUCT_LABEL = { ml_p50: "MeghDristi", ecmwf_raw: "Raw ECMWF" } as const;

export function Controls({ loading }: { loading: boolean }) {
  const { variable, lead, playing, set } = useMapStore();
  const { product, available } = useEffectiveProduct();
  const isMock = useLatest().data?.isMock ?? true;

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
      <div className="absolute inset-x-0 top-0 z-20 bg-amber-500/95 px-3 py-1.5 text-center text-xs font-medium text-black">
        {isMock
          ? "Placeholder data: these are synthetic fields for building the interface, not forecasts. For official warnings see IMD."
          : "Experimental research forecast, not an official warning or advisory. For official warnings see IMD."}
      </div>

      <aside className="absolute left-4 top-12 z-10 w-72 rounded-lg bg-black/70 p-4 text-white backdrop-blur">
        <h1 className="text-lg font-semibold leading-tight">MeghDristi</h1>
        <p className="mb-3 text-xs text-white/60">मेघदृष्टि · India weather &amp; risk map</p>

        <SearchBox />

        <label className="mb-1 block text-xs text-white/70" htmlFor="variable">
          Variable
        </label>
        <select
          id="variable"
          value={variable}
          onChange={(e) => set({ variable: e.target.value as typeof variable })}
          className="mb-3 w-full rounded bg-white/10 px-2 py-1.5 text-sm"
        >
          {VARIABLES.map((v) => (
            <option key={v} value={v} className="text-black">
              {VARIABLE_META[v].label}
            </option>
          ))}
        </select>

        <div className="mb-1 flex items-center justify-between text-xs text-white/70">
          <label htmlFor="lead">Lead time</label>
          <span className="text-white">Day {lead}</span>
        </div>
        <div className="mb-3 flex items-center gap-2">
          <button
            type="button"
            onClick={() => set({ playing: !playing })}
            aria-label={playing ? "Pause animation" : "Play animation"}
            className="h-7 w-7 shrink-0 rounded bg-white/15 text-sm hover:bg-white/25"
          >
            {playing ? "❚❚" : "▶"}
          </button>
          <input
            id="lead"
            type="range"
            min={LEADS[0]}
            max={LEADS[LEADS.length - 1]}
            step={1}
            value={lead}
            onChange={(e) => set({ lead: Number(e.target.value), playing: false })}
            className="w-full accent-amber-400"
          />
        </div>

        <div role="group" aria-label="Forecast product" className="grid grid-cols-2 gap-1 rounded bg-white/10 p-1 text-sm">
          {PRODUCTS.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={product === p}
              disabled={available !== null && !available.includes(p)}
              title={available !== null && !available.includes(p) ? "Not available for this variable yet" : undefined}
              onClick={() => set({ product: p })}
              className={`rounded px-2 py-1 disabled:cursor-not-allowed disabled:opacity-40 ${product === p ? "bg-white text-black" : "text-white/80 hover:bg-white/10"}`}
            >
              {PRODUCT_LABEL[p]}
            </button>
          ))}
        </div>
        <p className="mt-2 h-4 text-xs text-white/50">{loading ? "Loading…" : ""}</p>
      </aside>
    </>
  );
}
