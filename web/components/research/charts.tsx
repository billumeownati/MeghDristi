/**
 * Small dependency-free charts for the research page. They follow the site's light / dark tokens (CSS variables), scale
 * with their container, and carry hover tooltips and aria labels. Line charts are SVG; the bar-like charts are plain
 * HTML so their text stays readable on phones.
 */

export const PALETTE = {
  raw: "var(--c-raw)",
  bc: "var(--c-bc)",
  ridge: "var(--c-ridge)",
  unseen: "var(--c-unseen)",
  ml: "var(--c-ml)",
  tmax: "var(--c-tmax)",
  tmin: "var(--c-tmin)",
  rain: "var(--c-rain)",
} as const;

export const GROUP_COLORS = ["var(--g1)", "var(--g2)", "var(--g3)", "var(--g4)", "var(--g5)"];

export type LineSeries = {
  key: string;
  label: string;
  color: string;
  values: number[];
  dashed?: boolean;
  bold?: boolean;
  markers?: boolean;
};

export function LineChart({
  x,
  series,
  yMin,
  yMax,
  yTicks,
  format = (v) => v.toFixed(1),
  tipFormat,
  zeroLabel,
  label,
  xEvery = 1,
}: {
  x: string[];
  series: LineSeries[];
  yMin: number;
  yMax: number;
  yTicks: number[];
  format?: (v: number) => string;
  /** Number format for hover tooltips (defaults to `format`). */
  tipFormat?: (v: number) => string;
  /** Draw a labelled reference line at zero (for skill scores, climatology). */
  zeroLabel?: string;
  label: string;
  /** Label only every nth x position (for long series). */
  xEvery?: number;
}) {
  const W = 330;
  const H = 240;
  const m = { l: 40, r: 22, t: 12, b: 30 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const px = (i: number) => m.l + (x.length === 1 ? iw / 2 : (i / (x.length - 1)) * iw);
  const py = (v: number) => m.t + (1 - (v - yMin) / (yMax - yMin)) * ih;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={label}>
      {yTicks.map((t) => (
        <g key={t}>
          <line x1={m.l} x2={W - m.r} y1={py(t)} y2={py(t)} style={{ stroke: "var(--line)" }} />
          <text x={m.l - 7} y={py(t) + 3.5} textAnchor="end" fontSize="11.5" style={{ fill: "var(--muted)" }}>
            {format(t)}
          </text>
        </g>
      ))}
      {zeroLabel && yMin < 0 && yMax > 0 && (
        <g>
          <line x1={m.l} x2={W - m.r} y1={py(0)} y2={py(0)} strokeDasharray="2 4" style={{ stroke: "var(--ink)", strokeOpacity: 0.55 }} />
          <text
            x={W - m.r}
            y={py(0) - 6}
            textAnchor="end"
            fontSize="10.5"
            paintOrder="stroke"
            strokeWidth="3.5"
            strokeLinejoin="round"
            style={{ fill: "var(--muted)", stroke: "var(--paper)" }}
          >
            {zeroLabel}
          </text>
        </g>
      )}
      {x.map((t, i) =>
        i % xEvery === 0 ? (
          <text key={t} x={px(i)} y={H - 9} textAnchor="middle" fontSize="11.5" style={{ fill: "var(--muted)" }}>
            {t}
          </text>
        ) : null,
      )}
      {series.map((s) => {
        const d = s.values.map((v, i) => `${i ? "L" : "M"}${px(i).toFixed(1)} ${py(v).toFixed(1)}`).join("");
        return (
          <g key={s.key}>
            <path
              d={d}
              fill="none"
              strokeWidth={s.bold ? 3 : 2}
              strokeDasharray={s.dashed ? "5 4" : undefined}
              strokeLinejoin="round"
              strokeLinecap="round"
              style={{ stroke: s.color }}
            />
            {s.markers !== false &&
              s.values.map((v, i) => (
                <circle key={i} cx={px(i)} cy={py(v)} r={s.bold ? 4 : 3} strokeWidth={s.bold ? 2.4 : 1.8} style={{ fill: "var(--paper)", stroke: s.color }}>
                  <title>{`${s.label}, ${x[i]}: ${(tipFormat ?? format)(v)}`}</title>
                </circle>
              ))}
          </g>
        );
      })}
    </svg>
  );
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-2 font-sans text-[13px] text-ink">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-2">
          <svg width="22" height="8" aria-hidden="true">
            <line x1="1" x2="21" y1="4" y2="4" strokeWidth="3" strokeLinecap="round" strokeDasharray={i.dashed ? "4 3" : undefined} style={{ stroke: i.color }} />
          </svg>
          {i.label}
        </li>
      ))}
    </ul>
  );
}

/** Horizontal grouped bars: one block per category, one thin bar per variable. */
export function GroupedBars({
  rows,
  bars,
  max,
  label,
}: {
  rows: { name: string; values: number[] }[];
  bars: { label: string; color: string }[];
  max: number;
  label: string;
}) {
  return (
    <div role="img" aria-label={label} className="grid gap-x-10 gap-y-5 sm:grid-cols-2">
      {rows.map((r) => (
        <div key={r.name}>
          <p className="mb-2 text-[13.5px] font-medium text-ink">{r.name}</p>
          <div className="space-y-1">
            {r.values.map((v, i) => (
              <div key={i} className="flex items-center gap-2.5" title={`${r.name}, ${bars[i].label}: ${v}%`}>
                <div className="flex-1">
                  <div className="h-2 rounded-sm" style={{ width: `${Math.max(2, (v / max) * 100)}%`, background: bars[i].color }} />
                </div>
                <span className="w-8 text-right text-[11.5px] leading-none tabular-nums text-muted">{v}%</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

/** One stacked 100% bar per row. */
export function StackedBars({
  rows,
  groups,
  colors,
  label,
}: {
  rows: { name: string; values: number[] }[];
  groups: string[];
  colors: string[];
  label: string;
}) {
  return (
    <div role="img" aria-label={label} className="space-y-5">
      {rows.map((r) => {
        const total = r.values.reduce((a, b) => a + b, 0);
        return (
          <div key={r.name}>
            <p className="mb-1.5 text-[13.5px] font-medium text-ink">{r.name}</p>
            <div className="flex h-9 gap-[2px] overflow-hidden rounded">
              {r.values.map((v, i) => (
                <div
                  key={i}
                  className="flex items-center justify-center text-[12.5px] font-semibold text-white"
                  style={{ flexBasis: `${(v / total) * 100}%`, background: colors[i], textShadow: "0 0 2px rgba(0,0,0,.35)" }}
                  title={`${r.name}, ${groups[i]}: ${v}%`}
                >
                  {v >= 7 ? `${v}%` : ""}
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Columns with an optional dashed vertical marker between two columns. */
export function Columns({
  items,
  marker,
  label,
  yMax,
  ticks = [0, 100, 200, 300],
}: {
  items: { label: string; value: number }[];
  marker?: { before: number; text: string };
  label: string;
  yMax: number;
  ticks?: number[];
}) {
  return (
    <div role="img" aria-label={label} className="pl-9">
      <div className="relative h-60">
        {ticks.map((t) => (
          <div key={t} className="absolute inset-x-0 border-t border-line" style={{ bottom: `${(t / yMax) * 100}%` }}>
            <span className="absolute -left-9 w-7 -translate-y-1/2 text-right text-[11.5px] tabular-nums text-muted">{t}</span>
          </div>
        ))}
        <div className="absolute inset-0 flex items-end gap-1 sm:gap-2">
          {items.map((it) => (
            <div key={it.label} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end" title={`${it.label}: ${it.value}`}>
              <span className="mb-1 text-[12.5px] font-semibold tabular-nums text-ink">{it.value}</span>
              <div className="w-[70%] rounded-t-sm bg-accent" style={{ height: `${(it.value / yMax) * 100}%` }} />
            </div>
          ))}
        </div>
        {marker && (
          <div className="absolute inset-y-0 border-l border-dashed border-warn-ink" style={{ left: `${(marker.before / items.length) * 100}%` }}>
            <span className="absolute right-1.5 top-0 whitespace-nowrap text-[11.5px] text-warn-ink">{marker.text}</span>
          </div>
        )}
      </div>
      <div className="mt-2 flex gap-1 sm:gap-2">
        {items.map((it) => (
          <span key={it.label} className="min-w-0 flex-1 text-center text-[10.5px] text-muted sm:text-[11.5px]">
            {it.label}
          </span>
        ))}
      </div>
    </div>
  );
}

/** A dot with an interval per row, and a reference line at 1. */
export function IntervalDots({
  rows,
  min,
  max,
  label,
}: {
  rows: { name: string; ratio: number; lo: number; hi: number }[];
  min: number;
  max: number;
  label: string;
}) {
  const pos = (v: number) => `${((v - min) / (max - min)) * 100}%`;
  const ticks = [0.9, 1.0, 1.1, 1.2].filter((t) => t >= min && t <= max);
  return (
    <div role="img" aria-label={label} className="px-2">
      <div className="relative">
        {ticks.map((t) => (
          <div key={t} className={`absolute bottom-6 top-0 border-l ${t === 1 ? "border-dashed border-muted" : "border-line"}`} style={{ left: pos(t) }} />
        ))}
        <div className="relative space-y-3 pb-6">
          {rows.map((r) => {
            const c = r.lo > 1 ? "var(--c-ml)" : r.hi < 1 ? "var(--c-tmax)" : "var(--c-bc)";
            return (
              <div key={r.name}>
                <p className="text-[13px] text-ink">{r.name}</p>
                <div className="relative mt-1 h-5" title={`${r.name}: ${r.ratio.toFixed(2)} (${r.lo.toFixed(2)} to ${r.hi.toFixed(2)})`}>
                  <div className="absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full opacity-70" style={{ left: pos(r.lo), width: `calc(${pos(r.hi)} - ${pos(r.lo)})`, background: c }} />
                  <div className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-paper" style={{ left: pos(r.ratio), background: c }} />
                  <span className="absolute top-1/2 -translate-y-1/2 pl-2 text-[11.5px] tabular-nums text-muted" style={{ left: pos(r.hi) }}>
                    {r.ratio.toFixed(2)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
        <div className="absolute inset-x-0 bottom-0 h-5">
          {ticks.map((t) => (
            <span key={t} className="absolute -translate-x-1/2 text-[11.5px] tabular-nums text-muted" style={{ left: pos(t) }}>
              {t.toFixed(1)}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
