"use client";

import { useQuery } from "@tanstack/react-query";
import { PointSchema, type PointLead } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { VARIABLE_META } from "@/lib/variables";

class NoForecast extends Error {}

function fmt(v: number | null, digits: number): string {
  return v === null ? "–" : v.toFixed(digits);
}

/** Position of v within [lo, hi] as a percentage, clamped. */
function pct(v: number, lo: number, hi: number): number {
  return hi > lo ? Math.min(100, Math.max(0, ((v - lo) / (hi - lo)) * 100)) : 50;
}

function LeadRow({ row, lo, hi, digits, active }: { row: PointLead; lo: number; hi: number; digits: number; active: boolean }) {
  const hasBand = row.p10 !== null && row.p90 !== null;
  return (
    <tr className={active ? "bg-white/10" : ""}>
      <th scope="row" className="whitespace-nowrap py-1 pl-1 pr-2 text-left font-normal text-white/60">
        Day {row.lead}
      </th>
      <td className="w-full pr-2">
        <div className="relative h-3" aria-hidden="true">
          <div className="absolute inset-x-0 top-1/2 h-px bg-white/15" />
          {hasBand && (
            <div
              className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded bg-amber-400/50"
              style={{ left: `${pct(row.p10!, lo, hi)}%`, width: `${Math.max(1, pct(row.p90!, lo, hi) - pct(row.p10!, lo, hi))}%` }}
            />
          )}
          {row.p50 !== null && (
            <div className="absolute top-0 h-3 w-0.5 bg-amber-300" style={{ left: `${pct(row.p50, lo, hi)}%` }} />
          )}
          {row.raw !== null && (
            <div
              className="absolute top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-sky-300"
              style={{ left: `${pct(row.raw, lo, hi)}%` }}
            />
          )}
        </div>
      </td>
      <td className="whitespace-nowrap pr-1 text-right tabular-nums">{fmt(row.p50, digits)}</td>
      <td className="whitespace-nowrap pr-1 text-right tabular-nums text-sky-200/80">{fmt(row.raw, digits)}</td>
    </tr>
  );
}

export function PointPanel() {
  const { point, variable, lead, set } = useMapStore();
  const meta = VARIABLE_META[variable];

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
  const nums = rows.flatMap((r) => [r.p10, r.p50, r.p90, r.raw]).filter((v): v is number => v !== null);
  const lo = Math.min(...nums);
  const hi = Math.max(...nums);
  const digits = 1;
  const where = data ? [data.district?.name, data.state?.name].filter(Boolean).join(", ") : "";
  const title = point.name ?? `${point.lat.toFixed(2)}°N, ${point.lon.toFixed(2)}°E`;

  return (
    <section
      aria-label="Forecast for the selected place"
      className="absolute bottom-4 right-4 z-10 w-[min(20rem,calc(100vw-2rem))] rounded-lg bg-black/75 p-4 text-sm text-white backdrop-blur"
    >
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold leading-tight">{title}</h2>
          {where && <p className="truncate text-xs text-white/60">{where}</p>}
        </div>
        <button
          type="button"
          aria-label="Close forecast panel"
          onClick={() => set({ point: null })}
          className="h-6 w-6 shrink-0 rounded bg-white/10 text-xs hover:bg-white/20"
        >
          ✕
        </button>
      </div>

      {isPending && <p className="py-4 text-xs text-white/60">Loading…</p>}
      {error instanceof NoForecast && (
        <p className="py-2 text-xs text-white/70">
          No forecast here: the grid covers India&apos;s land only (not open sea, neighbouring countries or the smallest islands).
        </p>
      )}
      {error && !(error instanceof NoForecast) && (
        <p role="alert" className="py-2 text-xs text-red-300">
          Could not load the forecast for this place.
        </p>
      )}

      {data && (
        <>
          <p className="mb-1 text-xs text-white/70">
            {meta.label} ({meta.unit}) · cell {data.cell.lat.toFixed(2)}°N {data.cell.lon.toFixed(2)}°E
            {data.cell.elevationM !== null ? `, ${data.cell.elevationM} m` : ""}
          </p>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-white/45">
                <th className="pl-1 text-left font-normal" />
                <th className="text-left font-normal">
                  <span className="text-amber-300">▮</span> P50 · <span className="text-amber-400/60">▬</span> P10–P90
                </th>
                <th className="pr-1 text-right font-normal">P50</th>
                <th className="pr-1 text-right font-normal">
                  <span className="text-sky-300">●</span> ECMWF
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <LeadRow key={r.lead} row={r} lo={lo} hi={hi} digits={digits} active={r.lead === lead} />
              ))}
            </tbody>
          </table>
          {data.isMock && <p className="mt-2 text-[11px] text-amber-300/90">Placeholder numbers, not a forecast.</p>}
        </>
      )}
    </section>
  );
}
