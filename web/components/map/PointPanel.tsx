"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { dayNumber, leadDate, weekdayShort } from "@/lib/dates";
import { LEVEL_LABEL, RISK_IDS, RISKS } from "@/lib/risk";
import { PointSchema, type Point, type PointLead } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { useLatest } from "@/lib/use-latest";
import { TODAY, VARIABLE_META, type VariableId } from "@/lib/variables";
import { LocateButton } from "./LocateButton";
import { CARD } from "./parts";

class NoForecast extends Error {}

/** How each measure is written next to a number. */
const UNIT: Record<VariableId, { sign: string; digits: number }> = {
  tmax: { sign: "°", digits: 1 },
  tmin: { sign: "°", digits: 1 },
  rain: { sign: " mm", digits: 1 },
  rh: { sign: "%", digits: 0 },
  wind: { sign: " m/s", digits: 1 },
  mslp: { sign: " hPa", digits: 0 },
};

/** The two ends of the likely range in words. Whole numbers, but small rain amounts keep a decimal. */
function rangeText(low: number, high: number, rain: boolean): string {
  const short = (v: number) => String(rain && v < 10 ? Number(v.toFixed(1)) : Math.round(v));
  return short(low) === short(high) ? short(low) : `${short(low)} to ${short(high)}`;
}

/** Position of v within [lo, hi] as a percentage, clamped. */
function pct(v: number, lo: number, hi: number): number {
  return hi > lo ? Math.min(100, Math.max(0, ((v - lo) / (hi - lo)) * 100)) : 50;
}

function dayLabel(issue: string | undefined, lead: number): string {
  if (lead === TODAY) return "Today";
  const d = leadDate(issue, lead);
  return d ? `${weekdayShort(d)} ${dayNumber(d)}` : `Day ${lead}`;
}

/** Days on which each hazard is at least "possible" here, worst level first: "Cold wave likely Wed 23; possible Thu 24". */
function riskSummary(data: Point, issue: string | undefined): { label: string; color: string; text: string }[] {
  return RISK_IDS.flatMap((id) => {
    const r = RISKS[id];
    const flagged = (data.forecast[r.variable] ?? []).filter((row) => (row.risk ?? 0) >= 0.5);
    if (flagged.length === 0) return [];
    const parts = [3, 2, 1].flatMap((level) => {
      const days = flagged.filter((row) => Math.round(row.risk!) === level).map((row) => dayLabel(issue, row.lead));
      return days.length ? [`${LEVEL_LABEL[level].toLowerCase()} ${days.join(", ")}`] : [];
    });
    const worst = Math.round(Math.max(...flagged.map((row) => row.risk!)));
    return [{ label: r.label, color: r.colors[worst - 1], text: parts.join("; ") }];
  });
}

/** One grid for the headings and the days, so the columns line up. */
const COLUMNS = "grid grid-cols-[3.75rem_minmax(0,1fr)_4.25rem] items-center gap-x-3 px-2";

interface RowProps {
  row: PointLead;
  lo: number;
  hi: number;
  unit: { sign: string; digits: number };
  active: boolean;
  label: string;
  onSelect: () => void;
  risk: { color: string; text: string } | null;
  /** Whether this place and measure have our own forecast, or only the European one. */
  corrected: boolean;
  rain: boolean;
}

/** A day: our forecast large, the range it should fall in under it, and the uncorrected figure to the side. */
function DayRow({ row, lo, hi, unit, active, label, onSelect, risk, corrected, rain }: RowProps) {
  const hasBand = row.p10 !== null && row.p90 !== null;
  const value = corrected ? (row.mean ?? row.p50) : row.raw; // rain: the expected amount where the issue has it
  const number = (v: number) => (
    <>
      {v.toFixed(unit.digits)}
      <span className="text-sm font-medium">{unit.sign}</span>
    </>
  );
  return (
    <li className="border-b border-line last:border-b-0">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={active}
        title="Show this day on the map"
        className={`${COLUMNS} w-full rounded-lg py-2 text-left transition ${active ? "bg-accent-soft" : "hover:bg-paper"}`}
      >
        <span className={`whitespace-nowrap text-sm ${active ? "font-semibold text-accent-ink" : "font-medium"}`}>
          {label}
          {risk && (
            <span
              className="ml-1 inline-block h-2 w-2 rounded-full"
              style={{ background: risk.color }}
              title={risk.text}
              aria-label={risk.text}
              role="img"
            />
          )}
        </span>

        <span className="block min-w-0">
          {value === null ? (
            <span className="text-xs text-muted">Starts tomorrow</span>
          ) : (
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-lg font-semibold leading-tight tabular-nums">{number(value)}</span>
              {corrected && hasBand && (
                <span className="whitespace-nowrap text-xs tabular-nums text-muted">
                  likely {rangeText(row.p10!, row.p90!, rain)}
                  {unit.sign}
                </span>
              )}
            </span>
          )}
          {corrected && hasBand && value !== null && (
            <span className="relative mt-1.5 block h-1.5 rounded-full bg-line" aria-hidden="true">
              <span
                className="absolute h-1.5 rounded-full bg-link/40"
                style={{ left: `${pct(row.p10!, lo, hi)}%`, width: `${Math.max(2, pct(row.p90!, lo, hi) - pct(row.p10!, lo, hi))}%` }}
              />
              <span className="absolute -top-0.5 h-2.5 w-[3px] -translate-x-1/2 rounded-full bg-link" style={{ left: `${pct(value, lo, hi)}%` }} />
            </span>
          )}
        </span>

        <span className="whitespace-nowrap text-right text-sm tabular-nums text-muted">
          {corrected && row.raw !== null && number(row.raw)}
        </span>
      </button>
    </li>
  );
}

export function PointPanel() {
  const { point, variable, lead, set } = useMapStore();
  const meta = VARIABLE_META[variable];
  const issue = useLatest().data?.issue;

  const { data, isPending, error } = useQuery({
    queryKey: ["point", point?.lat, point?.lon],
    enabled: point !== null,
    retry: false,
    queryFn: async () => {
      const res = await fetch(`/api/point?lat=${point!.lat}&lon=${point!.lon}`);
      if (res.status === 404) throw new NoForecast();
      if (!res.ok) throw new Error(`point request failed: ${res.status}`);
      return PointSchema.parse(await res.json());
    },
  });
  if (!point) return null;

  const rows = data?.forecast[variable] ?? [];
  const nums = rows.flatMap((r) => [r.p10, r.p50, r.p90, r.mean ?? null]).filter((v): v is number => v !== null);
  const expected = rows.some((r) => (r.mean ?? null) !== null);
  const corrected = rows.some((r) => (r.mean ?? r.p50) !== null);
  const highUp = (meta.id === "tmax" || meta.id === "tmin") && (data?.cell.elevationM ?? 0) > 1000;
  const lo = Math.min(...nums);
  const hi = Math.max(...nums);
  const hazard = RISK_IDS.map((id) => RISKS[id]).find((r) => r.variable === variable);
  function rowRisk(r: PointLead) {
    const level = Math.round(r.risk ?? 0);
    return hazard && level >= 1 ? { color: hazard.colors[level - 1], text: `${hazard.label} ${LEVEL_LABEL[level].toLowerCase()}` } : null;
  }
  // A tapped spot has no name of its own: call it by its district, not by its coordinates.
  const district = data?.district ? `${data.district.name} district` : null;
  const title = point.name ?? district ?? `${point.lat.toFixed(2)}°N, ${point.lon.toFixed(2)}°E`;
  const where = data ? [point.name ? data.district?.name : null, data.state?.name].filter(Boolean).join(", ") : "";

  return (
    <section
      aria-label="Forecast for the selected place"
      className={`absolute z-10 flex flex-col text-sm text-ink max-sm:inset-x-0 max-sm:bottom-0 max-sm:rounded-t-2xl sm:bottom-[7.5rem] sm:right-[3.25rem] sm:max-h-[calc(100%-8.25rem)] sm:w-[22rem] lg:w-[25rem] sm:rounded-xl xl:bottom-3 xl:max-h-[calc(100%-1.5rem)] ${CARD}`}
    >
      <LocateButton className="absolute -top-14 right-3 sm:hidden" />
      <div className="min-h-0 overflow-y-auto p-4 max-sm:max-h-[62dvh] max-sm:pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold leading-tight">{title}</h2>
          {where && <p className="truncate text-xs text-muted">{where}</p>}
          {data?.district && (
            <Link href={`/district/${data.district.slug}`} prefetch={false} className="text-xs font-semibold text-link hover:underline">
              District forecast →
            </Link>
          )}
        </div>
        <button
          type="button"
          aria-label="Close forecast panel"
          onClick={() => set({ point: null })}
          className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs text-muted transition hover:bg-paper hover:text-ink"
        >
          ✕
        </button>
      </div>

      {isPending && <p className="py-4 text-xs text-muted">Loading…</p>}
      {error instanceof NoForecast && (
        <p className="py-2 text-xs text-muted">
          No forecast here: the grid covers India&apos;s land only (not open sea, neighbouring countries or the smallest islands).
        </p>
      )}
      {error && !(error instanceof NoForecast) && (
        <p role="alert" className="py-2 text-xs text-red-700">
          Could not load the forecast for this place.
        </p>
      )}

      {data && (
        <>
          <p className="mb-2 text-xs text-muted">
            {meta.label}, for the area about 27 km across around this spot.
          </p>
          {riskSummary(data, issue).map((r) => (
            <p key={r.label} className="mb-2 flex items-start gap-1.5 rounded-lg bg-warn-soft px-2 py-1.5 text-xs text-ink">
              <span className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{ background: r.color }} aria-hidden="true" />
              <span>
                <span className="font-medium">{r.label}</span> {r.text}
              </span>
            </p>
          ))}
          <div className={`${COLUMNS} border-b border-line pb-1 text-xs leading-tight text-muted`} aria-hidden="true">
            <span className="self-end">Day</span>
            <span className="self-end">{corrected ? "Our forecast" : "Forecast"}</span>
            <span className="text-right">{corrected ? "Before correction" : ""}</span>
          </div>
          <ul>
            {rows.map((r) => (
              <DayRow
                key={r.lead}
                row={r}
                lo={lo}
                hi={hi}
                unit={UNIT[variable]}
                active={r.lead === lead}
                label={dayLabel(issue, r.lead)}
                onSelect={() => set({ lead: r.lead, playing: false })}
                risk={rowRisk(r)}
                corrected={corrected}
                rain={meta.id === "rain"}
              />
            ))}
          </ul>
          <div className="mt-2 space-y-1.5 border-t border-line pt-2 text-xs leading-snug text-muted">
            {corrected ? (
              <>
                <p>
                  <span className="font-semibold text-ink">Likely:</span> the real value should fall in this range about 8 days
                  in 10. The shaded bar shows it, and the mark is our forecast.{" "}
                  <Link href="/accuracy" className="font-medium text-link hover:underline">
                    How accurate were we?
                  </Link>
                </p>
                <p>
                  <span className="font-semibold text-ink">Before correction:</span> the forecast of the European weather centre
                  (ECMWF). Ours adjusts it using past measurements from the India Meteorological Department.
                </p>
                {expected && (
                  <p>Our rain figure is an average, so on a day that will probably stay dry it can be at the top of the range or above it.</p>
                )}
              </>
            ) : (
              <p>
                This is the forecast of the European weather centre (ECMWF).{" "}
                {highUp ? "We do not correct temperatures above 1,000 m." : `We do not correct ${meta.label.toLowerCase()}.`}
              </p>
            )}
          </div>
          {data.isMock && <p className="mt-2 text-xs text-warn-ink">Placeholder numbers, not a forecast.</p>}
        </>
      )}
      </div>
    </section>
  );
}
