"use client";

import { useEffect, type ReactNode } from "react";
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
  ml_p50: "The European weather centre's (ECMWF) forecast, adjusted by our model using past measurements from the India Meteorological Department.",
  ecmwf_raw: "The European weather centre's (ECMWF) forecast, without our adjustment.",
} as const;
const RAIN_NOTE = "Average rain we expect: the European (ECMWF) forecast, adjusted by our model using past Indian measurements.";
const TODAY_NOTE = "Today shows the European (ECMWF) forecast without our adjustment, which starts from tomorrow.";

const RISK_NOTE = "The chance of this happening, using the India Meteorological Department's definition. Not an official warning.";

const SECTION = "mb-1.5 block text-xs font-semibold uppercase tracking-[0.08em] text-muted";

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
      if (window.location.search !== next) window.history.replaceState(null, "", next || window.location.pathname);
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

/** A progress line along the top of the map area while a new layer is on its way. */
function Loading() {
  return (
    <div className="pointer-events-none absolute inset-x-0 top-0 z-20 h-0.5 overflow-hidden" aria-hidden="true">
      <div className="h-0.5 w-1/3 animate-[slide_1.1s_ease-in-out_infinite] bg-link" />
    </div>
  );
}

/** Phone layout: search and variable pills on top, a bottom dock with the legend, day strip and forecast switch. */
function MobileControls() {
  const { variable, lead, risk } = useMapStore();
  const hasPoint = useMapStore((s) => s.point !== null);
  const { product } = useEffectiveProduct();
  return (
    <>
      <div className="absolute inset-x-0 top-2.5 z-10 flex flex-col gap-2 px-3">
        <div className={`${CARD} relative flex items-center gap-2 rounded-full py-1 pl-3.5 pr-3`}>
          <svg viewBox="0 0 20 20" className="h-4 w-4 shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            <circle cx="8.5" cy="8.5" r="5.5" />
            <path d="m13 13 4 4" />
          </svg>
          <SearchBox variant="pill" />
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
              <div className="min-w-0 flex-1">{risk ? <p className="text-xs leading-snug text-muted">{RISK_NOTE}</p> : <ProductToggle />}</div>
              <PlayButton className="shrink-0 py-1.5" />
            </div>
            {!risk && lead === TODAY && product === "ecmwf_raw" && <p className="mt-2 text-xs leading-snug text-muted">{TODAY_NOTE}</p>}
            <p className="mt-2 text-center text-xs text-muted">Research forecast, not an official warning</p>
          </div>
        </div>
      )}
    </>
  );
}

/** Computer layout: what to show on the left, its legend under it, and the days as a timeline below the map. */
function DesktopControls({ children }: { children?: ReactNode }) {
  const { variable, lead, risk } = useMapStore();
  const hasPoint = useMapStore((s) => s.point !== null);
  const latest = useLatest().data;
  const hasRisk = (latest?.risks.length ?? 0) > 0;
  const { product } = useEffectiveProduct();
  const rainExpected = variable === "rain" && latest?.rainExpected === true;
  const day = leadDate(latest?.issue, lead);

  return (
    <>
      <div className="pointer-events-none absolute bottom-3 left-3 top-3 z-10 flex w-[21rem] flex-col justify-between gap-3">
        <aside className={`pointer-events-auto min-h-0 overflow-y-auto rounded-xl p-3.5 text-ink ${CARD}`}>
          <SearchBox />

          <span className={SECTION}>Layer</span>
          <div className="mb-3.5">
            <VariableButtons />
          </div>

          {hasRisk && (
            <>
              <span className={SECTION}>Risk</span>
              <div className="mb-3.5">
                <RiskButtons />
              </div>
            </>
          )}

          {risk ? (
            <p className="text-xs leading-snug text-muted">{RISK_NOTE}</p>
          ) : (
            <>
              <span className={SECTION}>Forecast</span>
              <ProductToggle />
              <p className={`mt-2 text-xs leading-snug text-muted ${lead === TODAY ? "" : "[@media(max-height:760px)]:hidden"}`}>{lead === TODAY ? TODAY_NOTE : rainExpected && product === "ml_p50" ? RAIN_NOTE : PRODUCT_NOTE[product]}</p>
            </>
          )}
          {/* The header has no room for this below 768 px. */}
          <p className="mt-2 text-xs text-muted md:hidden">Research forecast, not an official warning</p>
        </aside>
        <div className="pointer-events-auto shrink-0">{children}</div>
      </div>

      {/* The timeline sits in what the side panel, and the place panel when open, leave free. */}
      <div className={`pointer-events-none absolute bottom-3 left-[22.5rem] z-10 flex justify-center right-3 ${hasPoint ? "xl:right-[29rem]" : ""}`}>
        <div className={`pointer-events-auto flex w-full max-w-[38rem] items-center gap-2 rounded-xl p-2 ${CARD}`}>
          <PlayButton className="w-[4.5rem] shrink-0 justify-center py-2" />
          <div className="min-w-0 flex-1">
            <p className="mb-1 truncate text-center text-xs text-muted">
              {day ? `${dateLong(day)} · ` : ""}
              {lead === TODAY ? "today" : `${lead} ${lead === 1 ? "day" : "days"} ahead`}
            </p>
            <DayChips />
          </div>
        </div>
      </div>
    </>
  );
}

/** The controls over the map: a side panel and timeline on a computer, a search bar and bottom dock on a phone. */
export function Controls({ loading, children }: { loading: boolean; children?: ReactNode }) {
  useMapBehaviour();
  const isMobile = useIsMobile();
  const isMock = useLatest().data?.isMock === true;
  return (
    <>
      {loading && <Loading />}
      {isMock && (
        <p className="absolute left-1/2 top-3 z-20 -translate-x-1/2 rounded-full bg-warn-soft px-3 py-1 text-xs font-semibold text-warn-ink max-sm:top-28">
          Placeholder data, not forecasts
        </p>
      )}
      {isMobile ? <MobileControls /> : <DesktopControls>{children}</DesktopControls>}
    </>
  );
}
