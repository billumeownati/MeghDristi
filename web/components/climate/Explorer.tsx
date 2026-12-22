"use client";

import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { useTheme, type Theme } from "@/components/theme";

/**
 * The climate explorer: a map of the long-term trend in every grid cell for one measure at a time, and that measure's
 * all-India value year by year. The data file is written by `meghdristi eda climate`.
 */

type Layer = {
  id: string;
  title: string;
  unit: string;
  note: string;
  from: number;
  to: number;
  slope: (number | null)[];
  significant: string;
  series: (number | null)[];
  india: { mean: number | null; slope_decade: number | null; p: number | null; break_year: number | null };
};
type Data = { lat: number[]; lon: number[]; layers: Layer[] };
type Ring = [number, number][];

const GROUPS: { name: string; ids: string[] }[] = [
  { name: "Rain", ids: ["rain_total", "very_wet", "wettest"] },
  { name: "Temperature", ids: ["tmax", "tmin", "hot_days"] },
  { name: "Humid heat", ids: ["humid_days", "wet_bulb"] },
];
const RAIN = new Set(GROUPS[0].ids);

// Diverging pair with a neutral middle. Rain: blue is wetter. Heat: red is more.
const BLUE = [42, 120, 214];
const RED = [227, 73, 72];
const MIDDLE: Record<Theme, number[]> = { light: [232, 230, 226], dark: [56, 56, 53] };

const STEP = 0.25; // grid spacing, degrees
const BOUNDS = { west: 68, east: 97.6, south: 6.4, north: 37.4 };
const SQUEEZE = Math.cos((22 * Math.PI) / 180); // a degree of longitude against one of latitude, at India's middle
const ASPECT = ((BOUNDS.east - BOUNDS.west) * SQUEEZE) / (BOUNDS.north - BOUNDS.south);

const key = (lat: number, lon: number) => `${Math.round(lat / STEP)}:${Math.round(lon / STEP)}`;

function colour(value: number, limit: number, theme: Theme, warmUp: boolean) {
  const t = Math.max(-1, Math.min(1, value / limit));
  const end = t >= 0 === warmUp ? RED : BLUE;
  const mid = MIDDLE[theme];
  return `rgb(${mid.map((m, i) => Math.round(m + (end[i] - m) * Math.abs(t))).join(",")})`;
}

/** A round number covering 95% of the cells, so that a few extreme ones do not wash out the rest. */
function scaleLimit(slope: (number | null)[]) {
  const a = slope.filter((v): v is number => v !== null).map(Math.abs).sort((x, y) => x - y);
  const q = a[Math.floor(a.length * 0.95)] || a[a.length - 1] || 1;
  const unit = 10 ** Math.floor(Math.log10(q));
  return [1, 2, 2.5, 5, 10].map((m) => m * unit).find((v) => v >= q) ?? q;
}

const signed = (v: number) => `${v > 0 ? "+" : ""}${Math.abs(v) >= 10 ? v.toFixed(0) : Math.abs(v) >= 1 ? v.toFixed(1) : v.toFixed(2)}`;

/** The width of an element, followed as it changes (0 until first measured). */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const watch = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  return [ref, width] as const;
}

export function Explorer() {
  const theme = useTheme();
  const [data, setData] = useState<Data | null>(null);
  const [outline, setOutline] = useState<Ring[]>([]);
  const [failed, setFailed] = useState(false);
  const [layerId, setLayerId] = useState("rain_total");
  const [clearOnly, setClearOnly] = useState(false);

  useEffect(() => {
    const stop = new AbortController();
    const get = async (url: string) => {
      const res = await fetch(url, { signal: stop.signal });
      if (!res.ok) throw new Error(`${url}: ${res.status}`);
      return res.json();
    };
    get("/data/climate-trends.json")
      .then(setData)
      .catch(() => !stop.signal.aborted && setFailed(true));
    get("/data/india-boundaries.json") // the map still works without it
      .then((geo) => setOutline(geo.features.flatMap((f: { geometry: { coordinates: Ring[][] } }) => f.geometry.coordinates.flat())))
      .catch(() => {});
    return () => stop.abort();
  }, []);

  const layer = data?.layers.find((l) => l.id === layerId);

  if (failed) return <p className="py-10 text-muted">The trend data could not be loaded. Reload the page to try again.</p>;
  if (!data || !layer) return <p className="py-10 text-muted">Loading the trends…</p>;

  const warmUp = !RAIN.has(layer.id);
  const cells = layer.slope.filter((v) => v !== null).length;
  const clear = [...layer.significant].filter((c) => c === "1").length;
  const { slope_decade: s, p } = layer.india;

  return (
    <div>
      <div className="flex flex-col gap-3">
        {GROUPS.map((g) => (
          <div key={g.name} className="flex flex-wrap items-center gap-2" role="group" aria-label={g.name}>
            <span className="w-28 shrink-0 text-xs font-medium uppercase tracking-wide text-muted max-sm:w-full">{g.name}</span>
            {g.ids.map((id) => {
              const item = data.layers.find((l) => l.id === id);
              return item ? (
                <button
                  key={id}
                  type="button"
                  aria-pressed={id === layerId}
                  onClick={() => setLayerId(id)}
                  className={`rounded-full border px-3 py-1.5 text-sm ${
                    id === layerId ? "border-accent bg-accent font-medium text-on-accent" : "border-line bg-surface text-ink hover:border-muted"
                  }`}
                >
                  {item.title}
                </button>
              ) : null;
            })}
          </div>
        ))}
      </div>

      {/* On a wide screen the map and the yearly record sit side by side. */}
      <div className="mt-8 grid items-start gap-8 lg:grid-cols-2">
      <div>
      <h2 className="font-serif text-2xl font-semibold tracking-tight text-ink">
        {layer.title}, {layer.from}–{layer.to}
      </h2>
      <p className="mt-1 text-sm text-muted">{layer.note}.</p>
      {s !== null && p !== null && (
        <p className="mt-3 text-[17px] leading-relaxed text-ink">
          Averaged over India: <strong>{signed(s)} {layer.unit} per decade</strong>
          {p < 0.05 ? ", a clear trend." : ", not a clear trend: it could be year-to-year noise."}
        </p>
      )}

      <div className="mt-4 rounded-xl border border-line bg-surface p-3 sm:p-4">
        <TrendMap data={data} layer={layer} outline={outline} theme={theme} warmUp={warmUp} clearOnly={clearOnly} />
        <label className="mt-3 flex cursor-pointer items-start gap-2 text-sm text-ink">
          <input type="checkbox" checked={clearOnly} onChange={(e) => setClearOnly(e.target.checked)} className="mt-1" />
          <span>
            Show only clear trends
            <span className="block text-muted">
              {clear.toLocaleString("en-IN")} of {cells.toLocaleString("en-IN")} places show a change that is unlikely to be chance.
            </span>
          </span>
        </label>
      </div>

      </div>
      <Series key={layer.id} layer={layer} />
      </div>
    </div>
  );
}

function TrendMap({
  data,
  layer,
  outline,
  theme,
  warmUp,
  clearOnly,
}: {
  data: Data;
  layer: Layer;
  outline: Ring[];
  theme: Theme;
  warmUp: boolean;
  clearOnly: boolean;
}) {
  const [box, width] = useWidth();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<{ cell: number; x: number; y: number } | null>(null);
  const limit = useMemo(() => scaleLimit(layer.slope), [layer]);
  const index = useMemo(() => new Map(data.lat.map((lat, i) => [key(lat, data.lon[i]), i])), [data]);
  const height = width / ASPECT;
  const perDegree = height / (BOUNDS.north - BOUNDS.south);

  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx || !width) return;
    const ratio = window.devicePixelRatio || 1;
    el.width = Math.round(width * ratio);
    el.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const x = (lon: number) => (lon - BOUNDS.west) * SQUEEZE * perDegree;
    const y = (lat: number) => (BOUNDS.north - lat) * perDegree;
    const w = STEP * SQUEEZE * perDegree;
    const h = STEP * perDegree;
    layer.slope.forEach((v, i) => {
      if (v === null) return;
      ctx.globalAlpha = clearOnly && layer.significant[i] !== "1" ? 0.12 : 1;
      ctx.fillStyle = colour(v, limit, theme, warmUp);
      ctx.fillRect(x(data.lon[i]) - w / 2, y(data.lat[i]) - h / 2, w + 0.6, h + 0.6); // overlap hides seams
    });
    ctx.globalAlpha = 1;
    ctx.strokeStyle = getComputedStyle(el).color;
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    for (const ring of outline) {
      ring.forEach(([lon, lat], i) => (i ? ctx.lineTo(x(lon), y(lat)) : ctx.moveTo(x(lon), y(lat))));
    }
    ctx.stroke();
  }, [data, layer, outline, theme, warmUp, clearOnly, limit, width, height, perDegree]);

  function point(e: PointerEvent<HTMLCanvasElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    const py = e.clientY - r.top;
    const cell = index.get(key(BOUNDS.north - py / perDegree, BOUNDS.west + px / (SQUEEZE * perDegree)));
    setHover(cell === undefined || layer.slope[cell] === null ? null : { cell, x: px, y: py });
  }

  const value = hover ? layer.slope[hover.cell] : null;
  return (
    <>
      <div ref={box} className="relative mx-auto w-full max-w-xl">
        <canvas
          ref={canvas}
          role="img"
          aria-label={`Map of India: change per decade in ${layer.title.toLowerCase()} in each place, ${layer.from} to ${layer.to}`}
          className="block w-full touch-pan-y text-ink/70"
          style={{ height: height || undefined }}
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={(e) => e.pointerType === "mouse" && setHover(null)}
        />
        {hover && value !== null && (
          <div
            className="pointer-events-none absolute z-10 w-44 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-lg"
            style={{ left: Math.max(0, Math.min(width - 176, hover.x + 12)), top: Math.max(0, hover.y - 72) }}
          >
            <p className="text-sm font-semibold text-ink">
              {signed(value)} {layer.unit} per decade
            </p>
            <p className="text-muted">{layer.significant[hover.cell] === "1" ? "Clear trend" : "Not a clear trend"}</p>
          </div>
        )}
      </div>
      <div className="mx-auto mt-3 max-w-xs">
        <div
          className="h-2.5 rounded-full"
          style={{ background: `linear-gradient(to right, ${[-1, -0.5, 0, 0.5, 1].map((t) => colour(t * limit, limit, theme, warmUp)).join(",")})` }}
        />
        <div className="mt-1 flex justify-between text-xs tabular-nums text-muted">
          <span>
            {signed(-limit)} {warmUp ? "less" : "drier"}
          </span>
          <span>0</span>
          <span>
            {signed(limit)} {warmUp ? "more" : "wetter"}
          </span>
        </div>
        <p className="mt-0.5 text-center text-xs text-muted">{layer.unit} per decade</p>
      </div>
    </>
  );
}

function Series({ layer }: { layer: Layer }) {
  const [at, setAt] = useState<number | null>(null);
  const [box, measured] = useWidth();
  const points = layer.series.map((v, i) => ({ year: layer.from + i, v })).filter((d): d is { year: number; v: number } => d.v !== null);
  const W = measured || 640; // drawn at its real size, so that the labels stay readable on a phone
  const H = 220;
  const m = { l: 44, r: 8, t: 10, b: 24 };
  const low = Math.min(...points.map((d) => d.v));
  const high = Math.max(...points.map((d) => d.v));
  const pad = (high - low) * 0.08 || 1;
  const px = (year: number) => m.l + ((year - layer.from) / (layer.to - layer.from)) * (W - m.l - m.r);
  const py = (v: number) => m.t + (1 - (v - low + pad) / (high - low + 2 * pad)) * (H - m.t - m.b);
  // The trend line of the headline figure: its slope, through the middle of the points.
  const slope = (layer.india.slope_decade ?? 0) / 10;
  const residual = points.map((d) => d.v - slope * d.year).sort((a, b) => a - b);
  const start = residual[Math.floor(residual.length / 2)] ?? 0;
  const line = (year: number) => py(start + slope * year);
  const digits = high >= 100 ? 0 : high >= 10 ? 1 : 2;
  const every = W < 480 ? 20 : 10;
  const years = Array.from({ length: 10 }, (_, i) => 1960 + i * every).filter((y) => y >= layer.from && y <= layer.to);
  const shown = at === null ? null : points[at];

  return (
    <figure className="rounded-xl border border-line bg-surface p-4 lg:sticky lg:top-4">
      <div ref={box} />
      <figcaption className="text-[17px] font-semibold text-ink">All-India average, year by year</figcaption>
      <p className="mt-1 min-h-5 text-sm text-muted" aria-live="polite">
        {shown ? `${shown.year}: ${shown.v.toFixed(digits)} ${layer.unit}` : "Point at the chart to read a year. Dashed: the trend."}
      </p>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="mt-1 h-auto w-full touch-pan-y"
        role="img"
        aria-label={`${layer.title}, all-India average for each year from ${layer.from} to ${layer.to}`}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const x = ((e.clientX - r.left) / r.width) * W;
          const year = layer.from + ((x - m.l) / (W - m.l - m.r)) * (layer.to - layer.from);
          setAt(points.reduce((best, d, i) => (Math.abs(d.year - year) < Math.abs(points[best].year - year) ? i : best), 0));
        }}
        onPointerLeave={() => setAt(null)}
      >
        {[low, (low + high) / 2, high].map((v) => (
          <g key={v}>
            <line x1={m.l} x2={W - m.r} y1={py(v)} y2={py(v)} style={{ stroke: "var(--line)" }} />
            <text x={m.l - 6} y={py(v) + 4} textAnchor="end" fontSize="13" style={{ fill: "var(--muted)" }}>
              {v.toFixed(digits)}
            </text>
          </g>
        ))}
        {years.map((y) => (
          <text key={y} x={px(y)} y={H - 6} textAnchor="middle" fontSize="13" style={{ fill: "var(--muted)" }}>
            {y}
          </text>
        ))}
        <path
          d={points.map((d, i) => `${i ? "L" : "M"}${px(d.year).toFixed(1)} ${py(d.v).toFixed(1)}`).join("")}
          fill="none"
          strokeWidth="2"
          strokeLinejoin="round"
          style={{ stroke: "var(--link)" }}
        />
        <line x1={px(layer.from)} x2={px(layer.to)} y1={line(layer.from)} y2={line(layer.to)} strokeWidth="2" strokeDasharray="6 5" style={{ stroke: "var(--ink)" }} />
        {shown && (
          <g>
            <line x1={px(shown.year)} x2={px(shown.year)} y1={m.t} y2={H - m.b} style={{ stroke: "var(--muted)" }} />
            <circle cx={px(shown.year)} cy={py(shown.v)} r="5" strokeWidth="2" style={{ fill: "var(--link)", stroke: "var(--surface)" }} />
          </g>
        )}
      </svg>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted">The numbers as a table</summary>
        <table className="mt-2 w-full max-w-xs text-left tabular-nums">
          <thead>
            <tr className="border-b border-line text-muted">
              <th className="py-1 font-medium">Year</th>
              <th className="py-1 font-medium">{layer.unit}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((d) => (
              <tr key={d.year} className="border-b border-line">
                <td className="py-1">{d.year}</td>
                <td className="py-1">{d.v.toFixed(digits)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
