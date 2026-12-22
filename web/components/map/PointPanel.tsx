"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { dayNumber, leadDate, weekdayShort } from "@/lib/dates";
import { LEVEL_LABEL, RISK_IDS, RISKS } from "@/lib/risk";
import { PointSchema, type Point, type PointLead } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { useLatest } from "@/lib/use-latest";
import { TODAY, VARIABLE_META } from "@/lib/variables";
import { LocateButton } from "./LocateButton";
import { CARD } from "./parts";

class NoForecast extends Error {}

function fmt(v: number | null, digits: number): string {
  return v === null ? "–" : v.toFixed(digits);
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

interface RowProps {
  row: PointLead;
  lo: number;
  hi: number;
  digits: number;
  active: boolean;
  label: string;
  onSelect: () => void;
  risk: { color: string; text: string } | null;
}

function LeadRow({ row, lo, hi, digits, active, label, onSelect, risk }: RowProps) {
  const hasBand = row.p10 !== null && row.p90 !== null;
  const value = row.mean ?? row.p50; // rain: the expected amount where the issue has it
  return (
    <tr className={active ? "bg-accent-soft" : ""}>
      <th scope="row" className="whitespace-nowrap py-0.5 pl-1 pr-2 text-left font-normal">
        <button
          type="button"
          onClick={onSelect}
          aria-pressed={active}
          title="Show this day on the map"
          className={`rounded px-1 py-1 text-left hover:text-ink max-sm:py-1.5 ${active ? "font-medium text-accent-ink" : "text-muted"}`}
        >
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
        </button>
      </th>
      <td className="w-full pr-2">
        <div className="relative h-3" aria-hidden="true">
          <div className="absolute inset-x-0 top-1/2 h-px bg-black/15" />
          {hasBand && (
            <div
              className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded bg-accent/25"
              style={{ left: `${pct(row.p10!, lo, hi)}%`, width: `${Math.max(1, pct(row.p90!, lo, hi) - pct(row.p10!, lo, hi))}%` }}
            />
          )}
          {value !== null && (
            <div className="absolute top-0 h-3 w-0.5 bg-accent" style={{ left: `${pct(value, lo, hi)}%` }} />
          )}
          {row.raw !== null && (
            <div
              className="absolute top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ink/60"
              style={{ left: `${pct(row.raw, lo, hi)}%` }}
            />
          )}
        </div>
      </td>
      <td className="whitespace-nowrap pr-1 text-right font-medium tabular-nums">{fmt(value, digits)}</td>
      <td className="whitespace-nowrap pr-1.5 text-right tabular-nums text-muted">{fmt(row.raw, digits)}</td>
    </tr>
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
  const nums = rows.flatMap((r) => [r.p10, r.p50, r.p90, r.raw, r.mean ?? null]).filter((v): v is number => v !== null);
  const expected = rows.some((r) => (r.mean ?? null) !== null);
  const central = expected ? "Expected" : "P50";
  const lo = Math.min(...nums);
  const hi = Math.max(...nums);
  const digits = 1;
  const hazard = RISK_IDS.map((id) => RISKS[id]).find((r) => r.variable === variable);
  function rowRisk(r: PointLead) {
    const level = Math.round(r.risk ?? 0);
    return hazard && level >= 1 ? { color: hazard.colors[level - 1], text: `${hazard.label} ${LEVEL_LABEL[level].toLowerCase()}` } : null;
  }
  const where = data ? [data.district?.name, data.state?.name].filter(Boolean).join(", ") : "";
  const title = point.name ?? `${point.lat.toFixed(2)}°N, ${point.lon.toFixed(2)}°E`;

  return (
    <section
      aria-label="Forecast for the selected place"
      className={`absolute z-10 text-sm text-ink max-sm:inset-x-0 max-sm:bottom-0 max-sm:rounded-t-2xl sm:bottom-4 sm:right-3 sm:w-[20.5rem] sm:rounded-xl ${CARD}`}
    >
      <LocateButton className="absolute -top-14 right-3 sm:hidden" />
      <div className="p-4 max-sm:max-h-[58dvh] max-sm:overflow-y-auto max-sm:pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold leading-tight">{title}</h2>
          {where && <p className="truncate text-xs text-muted">{where}</p>}
          {data?.district && (
            <Link href={`/district/${data.district.slug}`} prefetch={false} className="text-xs text-accent hover:underline">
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
            {meta.label} ({meta.unit}) · cell {data.cell.lat.toFixed(2)}°N {data.cell.lon.toFixed(2)}°E
            {data.cell.elevationM !== null ? `, ${data.cell.elevationM} m` : ""}
          </p>
          {riskSummary(data, issue).map((r) => (
            <p key={r.label} className="mb-2 flex items-start gap-1.5 rounded-lg bg-warn-soft px-2 py-1.5 text-xs text-ink">
              <span className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{ background: r.color }} aria-hidden="true" />
              <span>
                <span className="font-medium">{r.label}</span> {r.text}
              </span>
            </p>
          ))}
          <table className="w-full text-xs">
            <thead>
              <tr className="text-muted">
                <th className="pl-1 text-left font-normal" />
                <th className="text-left font-normal">
                  <span className="text-accent">▮</span> {central} · <span className="text-accent/40">▬</span> P10–P90
                </th>
                <th className="whitespace-nowrap pr-2 text-right font-normal">{central}</th>
                <th className="whitespace-nowrap pr-1 text-right font-normal">
                  <span className="text-ink/60">●</span> ECMWF
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <LeadRow
                  key={r.lead}
                  row={r}
                  lo={lo}
                  hi={hi}
                  digits={digits}
                  active={r.lead === lead}
                  label={dayLabel(issue, r.lead)}
                  onSelect={() => set({ lead: r.lead, playing: false })}
                  risk={rowRisk(r)}
                />
              ))}
            </tbody>
          </table>
          {rows.some((r) => r.lead === TODAY) && (
            <p className="mt-2 text-[11px] leading-snug text-muted">Today is the ECMWF forecast as issued; the corrected value and band start tomorrow.</p>
          )}
          {expected && (
            <p className="mt-2 text-[11px] leading-snug text-muted">
              Expected is the average amount, so it can sit high in the P10–P90 band, or above it, on days that will probably be dry.
            </p>
          )}
          {data.isMock && <p className="mt-2 text-[11px] text-warn-ink">Placeholder numbers, not a forecast.</p>}
        </>
      )}
      </div>
    </section>
  );
}
