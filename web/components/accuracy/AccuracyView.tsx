"use client";

import { useState, type ReactNode } from "react";
import type { LiveScores, ScoreRow } from "@/lib/accuracy";
import past from "@/lib/accuracy-past.json";
import { dayMonth, monthYear } from "@/lib/dates";

const MEASURES = [
  { id: "tmax", label: "Max temperature", unit: "°C" },
  { id: "tmin", label: "Min temperature", unit: "°C" },
  { id: "rain", label: "Rain", unit: "mm" },
] as const;

type Measure = (typeof MEASURES)[number];

const LEADS = [1, 2, 3, 4, 5, 6, 7];
const SHOWN_DAYS = 14;

const day = (iso: string) => dayMonth(new Date(`${iso}T00:00:00Z`));
const ahead = (lead: number) => (lead === 1 ? "1 day ahead" : `${lead} days ahead`);
const percent = (v: number) => `${Math.round(v * 100)}%`;

/** Error, bias and share inside the likely range over several days, as if scored together. */
function pool(rows: ScoreRow[]) {
  const n = rows.reduce((a, r) => a + r.n, 0);
  const mean = (f: (r: ScoreRow) => number) => rows.reduce((a, r) => a + r.n * f(r), 0) / n;
  const covered = rows.every((r) => r.coverage !== null);
  return { rmse: Math.sqrt(mean((r) => r.rmse ** 2)), bias: mean((r) => r.bias), coverage: covered ? mean((r) => r.coverage!) : null };
}

/** "0.2 °C too warm", or "about right" when it rounds to nothing. */
function leaning(bias: number, m: Measure) {
  if (Math.abs(bias) < 0.05) return "neither high nor low";
  const [over, under] = m.id === "rain" ? ["too wet", "too dry"] : ["too warm", "too cool"];
  return `${Math.abs(bias).toFixed(1)} ${m.unit} ${bias > 0 ? over : under}`;
}

function Choice({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {children}
    </div>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${
        on ? "border-accent bg-accent text-on-accent" : "border-line bg-surface hover:border-muted"
      }`}
    >
      {children}
    </button>
  );
}

function Key() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
      <li className="flex items-center gap-2">
        <span className="h-2.5 w-5 rounded-sm bg-link" aria-hidden="true" />
        Our forecast
      </li>
      <li className="flex items-center gap-2">
        <span className="h-2.5 w-5 rounded-sm bg-(--c-bc)" aria-hidden="true" />
        Before correction
      </li>
    </ul>
  );
}

/** Two bars with their numbers: how far off we were, and how far off the forecast we started from was. */
function Pair({ label, ours, raw, max, unit }: { label: string; ours: number; raw: number; max: number; unit: string }) {
  const bar = (value: number, color: string, name: string, strong: boolean) => (
    <span className="flex items-center gap-2">
      <span className="min-w-0 flex-1">
        <span className={`block h-2.5 rounded-r ${color}`} style={{ width: `${Math.max(1, (value / max) * 100)}%` }} aria-hidden="true" />
      </span>
      <span className={`w-16 shrink-0 text-right text-sm tabular-nums ${strong ? "font-semibold" : "text-muted"}`}>
        <span className="sr-only">{name}: </span>
        {value.toFixed(1)} {unit}
      </span>
    </span>
  );
  return (
    <li className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-3 border-b border-line py-2.5 last:border-b-0">
      <span className="text-sm font-medium">{label}</span>
      <span className="space-y-0.5">
        {bar(ours, "bg-link", "Our forecast", true)}
        {bar(raw, "bg-(--c-bc)", "Before correction", false)}
      </span>
    </li>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-3xl font-semibold leading-tight">{value}</p>
      <p className="mt-1 text-sm text-muted">{note}</p>
    </div>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-xl border border-line bg-surface p-4">{children}</p>;
}

/** The forecasts this site actually published. */
function Live({ live, measure }: { live: LiveScores | null | undefined; measure: Measure }) {
  const [lead, setLead] = useState(1);
  if (live === undefined) return <Empty>Loading the latest scores…</Empty>;
  if (live === null) return <Empty>The latest scores are not available right now.</Empty>;
  if (live.rows.length === 0) {
    return (
      <Empty>
        No day has been checked yet.
        {live.started && ` The first forecast published here was on ${day(live.started)}.`} A day is checked after the India
        Meteorological Department publishes what it measured, usually a day or two later.
      </Empty>
    );
  }

  const mine = live.rows.filter((r) => r.variable === measure.id && r.lead === lead);
  const days = [...new Set(mine.map((r) => r.date))].flatMap((date) => {
    const ours = mine.find((r) => r.date === date && !r.raw);
    const raw = mine.find((r) => r.date === date && r.raw);
    return ours && raw ? [{ date, ours, raw }] : [];
  }); // newest first, as the database returns them

  const picker = (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <span className="text-sm text-muted">Days ahead</span>
      <Choice label="Days ahead">
        {LEADS.map((l) => (
          <Chip key={l} on={l === lead} onClick={() => setLead(l)}>
            {l}
          </Chip>
        ))}
      </Choice>
    </div>
  );

  if (days.length === 0) {
    return (
      <div className="space-y-4">
        {picker}
        <Empty>No forecast made {ahead(lead)} has been checked yet.</Empty>
      </div>
    );
  }

  const ours = pool(days.map((d) => d.ours));
  const raw = pool(days.map((d) => d.raw));
  const max = Math.max(...days.slice(0, SHOWN_DAYS).flatMap((d) => [d.ours.rmse, d.raw.rmse]));
  const span = days.length === 1 ? day(days[0].date) : `${day(days.at(-1)!.date)} to ${day(days[0].date)}`;
  return (
    <div className="space-y-4">
      {picker}
      <p className="text-sm text-muted">
        {days.length} {days.length === 1 ? "day" : "days"} checked: {span}.
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile label="Our typical miss" value={`${ours.rmse.toFixed(1)} ${measure.unit}`} note={`On average ${leaning(ours.bias, measure)}.`} />
        <Tile label="Before correction" value={`${raw.rmse.toFixed(1)} ${measure.unit}`} note={`On average ${leaning(raw.bias, measure)}.`} />
        {ours.coverage !== null && (
          <Tile label="Inside our likely range" value={percent(ours.coverage)} note="We aim for about 80%." />
        )}
      </div>
      <div className="rounded-xl border border-line bg-surface p-4">
        <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">Typical miss, day by day</h3>
          <Key />
        </div>
        <ul>
          {days.slice(0, SHOWN_DAYS).map((d) => (
            <Pair key={d.date} label={day(d.date)} ours={d.ours.rmse} raw={d.raw.rmse} max={max} unit={measure.unit} />
          ))}
        </ul>
      </div>
    </div>
  );
}

/** The same model on months it never learned from, before the site went live. */
function Past({ measure }: { measure: Measure }) {
  const rows = past.variables[measure.id];
  const max = Math.max(...rows.flatMap((r) => [r.ours.rmse, r.raw.rmse]));
  const first = rows[0].ours.coverage;
  return (
    <div className="space-y-4">
      <p>
        Before the site went live, we ran the same model on {monthYear(new Date(`${past.first}T00:00:00Z`))} to{" "}
        {monthYear(new Date(`${past.last}T00:00:00Z`))}, months it had never learned from, at {past.places} places.
        {first !== undefined && ` One day ahead, the measured value fell inside our likely range ${percent(first)} of the time.`}
      </p>
      <div className="rounded-xl border border-line bg-surface p-4">
        <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">Typical miss by days ahead</h3>
          <Key />
        </div>
        <ul>
          {rows.map((r) => (
            <Pair key={r.lead} label={ahead(r.lead)} ours={r.ours.rmse} raw={r.raw.rmse} max={max} unit={measure.unit} />
          ))}
        </ul>
      </div>
      <p className="text-sm text-muted">
        This test used saved copies of the European forecasts, and the 2026 measurements are the Department&apos;s early
        figures, so treat small differences with care.
      </p>
    </div>
  );
}

export function AccuracyView({ live }: { live: LiveScores | null | undefined }) {
  const [id, setId] = useState<Measure["id"]>("tmax");
  const measure = MEASURES.find((m) => m.id === id)!;
  return (
    <>
      <Choice label="Measure">
        {MEASURES.map((m) => (
          <Chip key={m.id} on={m.id === id} onClick={() => setId(m.id)}>
            {m.label}
          </Chip>
        ))}
      </Choice>
      <p className="mt-4 text-sm text-muted">
        <span className="font-semibold text-ink">Typical miss</span> is how far the forecast usually was from what was measured,
        across India, with big misses counting extra. Smaller is better.
        {measure.id === "rain"
          ? " For rain it is driven by a few very heavy downpours."
          : " Temperatures are checked below 1,000 m, where we correct them."}
      </p>

      <h2 className="mb-3 mt-10 font-serif text-2xl font-semibold tracking-tight text-balance">Forecasts published on this site</h2>
      <Live live={live} measure={measure} />

      <h2 className="mb-3 mt-10 font-serif text-2xl font-semibold tracking-tight text-balance">Tested on past months</h2>
      <Past measure={measure} />
    </>
  );
}
