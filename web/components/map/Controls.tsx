"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { LogoMark } from "@/components/Logo";
import { ThemeToggle } from "@/components/theme";
import { dateLong, leadDate } from "@/lib/dates";
import { searchFromState, stateFromSearch, useMapStore } from "@/lib/store";
import { useEffectiveProduct, useLatest } from "@/lib/use-latest";
import { useIsMobile } from "@/lib/use-mobile";
import { TODAY, VARIABLE_META } from "@/lib/variables";
import { Legend } from "./Legend";
import { LocateButton } from "./LocateButton";
import { SearchBox } from "./SearchBox";
import {
  CARD,
  DayChips,
  PlayButton,
  ProductToggle,
  RiskButtons,
  VariableButtons,
  VariableChips,
  useLeads,
} from "./parts";

const PRODUCT_NOTE = {
  ml_p50: "ECMWF forecast corrected by a machine-learning model trained on IMD observations.",
  ecmwf_raw: "The ECMWF forecast as issued, with no correction.",
} as const;
const RAIN_NOTE = "Expected rainfall: ECMWF corrected by a machine-learning model trained on IMD observations.";
const TODAY_NOTE = "Today is the ECMWF forecast as issued. The correction covers tomorrow onward.";

const RISK_NOTE = "The chance a place meets IMD's criterion, read from the model's forecast range. Not a warning.";

const SECTION = "mb-2 block text-xs font-medium text-muted";

/** What the two layouts share: the link <-> state sync, the play loop, and keeping the chosen day valid. */
function useMapBehaviour() {
  const set = useMapStore((s) => s.set);
  const playing = useMapStore((s) => s.playing);
  const lead = useMapStore((s) => s.lead);
  const risk = useMapStore((s) => s.risk);
  const leads = useLeads();
  const latest = useLatest().data;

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

  // A link may name a day or a risk layer the live issue does not have (for example "today" before it was published),
  // and risk layers have no "today".
  useEffect(() => {
    if (!latest) return;
    if (risk && !latest.risks.includes(risk)) set({ risk: null });
    else if (leads.length > 0 && !leads.includes(lead)) set({ lead: leads.includes(1) ? 1 : leads[0] });
  }, [latest, leads, lead, risk, set]);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      const cur = useMapStore.getState().lead;
      const i = leads.indexOf(cur);
      set({ lead: leads[(i + 1) % leads.length] });
    }, 1300);
    return () => clearInterval(id);
  }, [playing, leads, set]);
}

function Banner({ isMock }: { isMock: boolean }) {
  return (
    <div className="absolute inset-x-0 top-0 z-20 flex h-9 items-center justify-center gap-2.5 border-b border-line bg-surface/95 pl-3 pr-44 text-xs text-muted sm:pr-60">
      <span className="shrink-0 rounded border border-warn-ink/40 bg-warn-soft px-1.5 py-px text-[11px] font-medium text-warn-ink max-sm:hidden">
        {isMock ? "Placeholder" : "Experimental"}
      </span>
      <span className="truncate sm:hidden">{isMock ? "Not real forecasts" : "Not an official warning"}</span>
      <span className="hidden truncate sm:inline">
        {isMock
          ? "Synthetic fields for building the interface, not forecasts. For official warnings see IMD."
          : "Research forecast, not an official warning. For official warnings see IMD."}
      </span>
      <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1">
        <Link href="/district" prefetch={false} className="rounded-full px-2 py-1 text-xs font-medium text-accent hover:underline">
          Districts
        </Link>
        <Link href="/climate" prefetch={false} className="rounded-full px-2 py-1 text-xs font-medium text-accent hover:underline max-sm:hidden">
          Climate
        </Link>
        <Link href="/research" className="rounded-full px-2 py-1 text-xs font-medium text-accent hover:underline">
          Research
        </Link>
        <ThemeToggle />
      </div>
    </div>
  );
}

/** Phone layout: search bar and variable pills on top, a bottom dock with the legend, day strip and forecast switch. */
function MobileControls({ loading }: { loading: boolean }) {
  const { variable, lead, risk } = useMapStore();
  const hasPoint = useMapStore((s) => s.point !== null);
  const { product } = useEffectiveProduct();
  return (
    <>
      <div className="absolute inset-x-0 top-11 z-10 flex flex-col gap-2 px-3">
        <div className={`${CARD} relative flex items-center gap-2 rounded-full py-1 pl-2 pr-3`}>
          <LogoMark size={30} idPrefix="ctl" className="shrink-0" />
          <SearchBox variant="pill" />
          {loading && <div className="absolute inset-x-6 bottom-0 h-0.5 overflow-hidden rounded-full" aria-hidden="true"><div className="h-0.5 w-1/3 animate-[slide_1.1s_ease-in-out_infinite] bg-accent" /></div>}
        </div>
        <VariableChips />
      </div>

      {!hasPoint && (
        <div className="absolute inset-x-0 bottom-0 z-10 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <LocateButton className="absolute -top-14 right-3 sm:hidden" />
          <div className={`${CARD} rounded-2xl p-3`}>
            <Legend meta={VARIABLE_META[variable]} bare />
            <div className="mt-3">
              <DayChips />
            </div>
            <div className="mt-2.5 flex items-center gap-2">
              <div className="min-w-0 flex-1">{risk ? <p className="text-[11px] leading-snug text-muted">{RISK_NOTE}</p> : <ProductToggle />}</div>
              <PlayButton className="shrink-0 py-1.5" />
            </div>
            {!risk && lead === TODAY && product === "ecmwf_raw" && <p className="mt-2 text-xs leading-snug text-muted">{TODAY_NOTE}</p>}
          </div>
        </div>
      )}
    </>
  );
}

function DesktopControls({ loading, children }: { loading: boolean; children?: ReactNode }) {
  const { variable, lead, risk } = useMapStore();
  const hasRisk = (useLatest().data?.risks.length ?? 0) > 0;
  const { product } = useEffectiveProduct();
  const latest = useLatest().data;
  const rainExpected = variable === "rain" && latest?.rainExpected === true;
  const [collapsed, setCollapsed] = useState(false);
  const day = leadDate(latest?.issue, lead);

  return (
    <div className="pointer-events-none absolute bottom-4 left-3 top-12 z-10 flex w-80 flex-col justify-between gap-3">
      <aside className={`pointer-events-auto relative min-h-0 overflow-y-auto rounded-xl p-4 text-ink ${CARD}`}>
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

          <span className={SECTION}>Show</span>
          <div className="mb-4">
            <VariableButtons />
          </div>

          {hasRisk && (
            <>
              <span className={SECTION}>Risk</span>
              <div className="mb-5">
                <RiskButtons />
              </div>
            </>
          )}

          <div className="mb-2 flex items-center justify-between">
            <span className={`${SECTION} mb-0`}>Forecast day</span>
            <PlayButton />
          </div>
          <DayChips />
          <p className="mb-5 mt-2 text-xs text-muted">
            {day ? `${dateLong(day)} · ` : ""}
            {lead === TODAY ? "today" : `day ${lead} ahead`}
          </p>

          {risk ? (
            <p className="text-xs leading-snug text-muted">{RISK_NOTE}</p>
          ) : (
            <>
              <span className={SECTION}>Forecast</span>
              <ProductToggle />
              <p className="mt-2 text-xs leading-snug text-muted">{lead === TODAY ? TODAY_NOTE : rainExpected && product === "ml_p50" ? RAIN_NOTE : PRODUCT_NOTE[product]}</p>
            </>
          )}

          <Link href="/climate" prefetch={false} className="group mt-4 flex items-center justify-between border-t border-line pt-3 text-sm font-medium text-accent">
            <span>How has the climate changed?</span>
            <span aria-hidden="true" className="transition group-hover:translate-x-0.5">
              →
            </span>
          </Link>
          <Link href="/research" className="group mt-2 flex items-center justify-between text-sm font-medium text-accent">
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
  );
}

/** The controls: the banner, then the left panel on a computer or the search bar and bottom dock on a phone. */
export function Controls({ loading, children }: { loading: boolean; children?: ReactNode }) {
  useMapBehaviour();
  const isMobile = useIsMobile();
  const isMock = useLatest().data?.isMock === true; // until the issue loads, show the real-forecast wording
  return (
    <>
      <Banner isMock={isMock} />
      {isMobile ? <MobileControls loading={loading} /> : <DesktopControls loading={loading}>{children}</DesktopControls>}
    </>
  );
}
