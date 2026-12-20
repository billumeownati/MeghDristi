import type { VariableMeta } from "./variables";

type RGBA = [number, number, number, number];

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Map a physical value to an RGBA colour using the variable's stops (linear interpolation between stops). */
export function colorFor(meta: VariableMeta, value: number, alpha = 235): RGBA {
  const [lo, hi] = meta.domain;
  let t = (value - lo) / (hi - lo);
  t = Math.min(1, Math.max(0, t));
  if (meta.sqrt) t = Math.sqrt(t);
  const pos = t * (meta.stops.length - 1);
  const i = Math.min(meta.stops.length - 2, Math.floor(pos));
  const f = pos - i;
  const a = hexToRgb(meta.stops[i]);
  const b = hexToRgb(meta.stops[i + 1]);
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
    alpha,
  ];
}

/** CSS linear-gradient for a legend bar. Stops are evenly spaced, matching colorFor for non-sqrt scales. */
export function legendGradient(meta: VariableMeta): string {
  const n = meta.stops.length - 1;
  if (!meta.sqrt) return `linear-gradient(to right, ${meta.stops.join(", ")})`;
  // For sqrt scales, stop k sits at value fraction (k/n)^2 of the domain.
  const parts = meta.stops.map((c, k) => `${c} ${(Math.pow(k / n, 2) * 100).toFixed(1)}%`);
  return `linear-gradient(to right, ${parts.join(", ")})`;
}
