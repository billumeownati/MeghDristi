import { riskOfProduct, UNLIKELY_RGBA } from "./risk";
import type { Cells, Grid } from "./schema";
import type { VariableMeta } from "./variables";

export interface Raster {
  canvas: HTMLCanvasElement;
  /** [west, south, east, north] in degrees, for deck.gl's BitmapLayer. */
  bounds: [number, number, number, number];
}

const PX_PER_DEGREE = 22;
const MERCATOR_LIMIT = 85;

const mercY = (latDeg: number) => Math.log(Math.tan(Math.PI / 4 + (Math.min(MERCATOR_LIMIT, Math.max(-MERCATOR_LIMIT, latDeg)) * Math.PI) / 360));
const latFromMercY = (y: number) => ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI;

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** 256-entry colour table for a variable (interpolated between its stops). */
function lookup(meta: VariableMeta): Uint8ClampedArray {
  const lut = new Uint8ClampedArray(256 * 3);
  const rgb = meta.stops.map(hexToRgb);
  for (let k = 0; k < 256; k++) {
    const pos = (k / 255) * (rgb.length - 1);
    const i = Math.min(rgb.length - 2, Math.floor(pos));
    const f = pos - i;
    for (let c = 0; c < 3; c++) lut[k * 3 + c] = rgb[i][c] + (rgb[i + 1][c] - rgb[i][c]) * f;
  }
  return lut;
}

function outlineRings(boundaries: GeoJSON.FeatureCollection | undefined): number[][][] {
  const f = boundaries?.features.find((x) => x.properties?.kind === "outline");
  if (!f) return [];
  const g = f.geometry;
  if (g.type === "Polygon") return g.coordinates;
  if (g.type === "MultiPolygon") return g.coordinates.flat();
  return [];
}

/**
 * Draw the forecast as a smooth image: each pixel blends the four nearest grid cells, counting only cells that
 * have a value, so the field has no blocky edges and gaps stay gaps. The image is laid out in Web Mercator rows so
 * it lines up with the map, and clipped to India's outline so coastal cells do not spill into the sea.
 */
export function buildRaster(
  cells: Cells,
  grid: Grid,
  meta: VariableMeta,
  boundaries: GeoJSON.FeatureCollection | undefined,
): Raster | null {
  if (typeof document === "undefined" || cells.count === 0) return null;
  const r = cells.resolution;
  let minLat = Infinity,
    maxLat = -Infinity,
    minLon = Infinity,
    maxLon = -Infinity;
  for (let i = 0; i < cells.count; i++) {
    minLat = Math.min(minLat, cells.lat[i]);
    maxLat = Math.max(maxLat, cells.lat[i]);
    minLon = Math.min(minLon, cells.lon[i]);
    maxLon = Math.max(maxLon, cells.lon[i]);
  }
  const cols = Math.round((maxLon - minLon) / r) + 1;
  const rows = Math.round((maxLat - minLat) / r) + 1;
  const field = new Float32Array(cols * rows).fill(NaN);
  for (let i = 0; i < cells.count; i++) {
    const raw = grid.values[i];
    if (raw === grid.missing) continue;
    const c = Math.round((cells.lon[i] - minLon) / r);
    const rr = Math.round((cells.lat[i] - minLat) / r);
    field[rr * cols + c] = raw * grid.scale + grid.offset;
  }

  const west = minLon - r / 2;
  const east = maxLon + r / 2;
  const south = minLat - r / 2;
  const north = maxLat + r / 2;
  const width = Math.round((east - west) * PX_PER_DEGREE);
  const yS = mercY(south);
  const yN = mercY(north);
  const height = Math.round(((yN - yS) / (((east - west) * Math.PI) / 180)) * width);

  const lut = lookup(meta);
  const [lo, hi] = meta.domain;
  // Risk levels are categories: each pixel takes its own cell's colour, with no blending between levels.
  const risk = riskOfProduct(grid.product);
  const levelRgb = risk?.colors.map(hexToRgb);
  const image = new ImageData(width, height);
  const px = image.data;
  for (let y = 0; y < height; y++) {
    const lat = latFromMercY(yN - ((y + 0.5) / height) * (yN - yS));
    const fr = (lat - minLat) / r;
    const r0 = Math.floor(fr);
    const tr = fr - r0;
    for (let x = 0; x < width; x++) {
      const fc = (west + ((x + 0.5) / width) * (east - west) - minLon) / r;
      const c0 = Math.floor(fc);
      const tc = fc - c0;
      if (levelRgb) {
        const rr = Math.round(fr);
        const cc = Math.round(fc);
        if (rr < 0 || rr >= rows || cc < 0 || cc >= cols) continue;
        const v = field[rr * cols + cc];
        if (Number.isNaN(v)) continue;
        const level = Math.round(v);
        const [red, green, blue, alpha] = level >= 1 ? [...levelRgb[Math.min(level, 3) - 1], 255] : UNLIKELY_RGBA;
        px.set([red, green, blue, alpha], (y * width + x) * 4);
        continue;
      }
      let wsum = 0;
      let vsum = 0;
      for (let dr = 0; dr < 2; dr++) {
        const rr = r0 + dr;
        if (rr < 0 || rr >= rows) continue;
        const wr = dr ? tr : 1 - tr;
        for (let dc = 0; dc < 2; dc++) {
          const cc = c0 + dc;
          if (cc < 0 || cc >= cols) continue;
          const v = field[rr * cols + cc];
          if (Number.isNaN(v)) continue;
          const w = wr * (dc ? tc : 1 - tc);
          wsum += w;
          vsum += w * v;
        }
      }
      if (wsum < 0.2) continue;
      let t = (vsum / wsum - lo) / (hi - lo);
      t = Math.min(1, Math.max(0, t));
      if (meta.sqrt) t = Math.sqrt(t);
      const k = Math.round(t * 255) * 3;
      const o = (y * width + x) * 4;
      px[o] = lut[k];
      px[o + 1] = lut[k + 1];
      px[o + 2] = lut[k + 2];
      // Soft edge where the data stops: full opacity once at least half the neighbourhood has a value.
      px[o + 3] = Math.round(255 * Math.min(1, Math.max(0, (wsum - 0.2) / 0.4)));
    }
  }

  const raw = document.createElement("canvas");
  raw.width = width;
  raw.height = height;
  raw.getContext("2d")!.putImageData(image, 0, 0);

  const out = document.createElement("canvas");
  out.width = width;
  out.height = height;
  const ctx = out.getContext("2d")!;
  const rings = outlineRings(boundaries);
  if (rings.length > 0) {
    const path = new Path2D();
    for (const ring of rings) {
      ring.forEach(([lon, lat], i) => {
        const x = ((lon - west) / (east - west)) * width;
        const y = ((yN - mercY(lat)) / (yN - yS)) * height;
        if (i === 0) path.moveTo(x, y);
        else path.lineTo(x, y);
      });
      path.closePath();
    }
    ctx.clip(path, "evenodd");
  }
  ctx.drawImage(raw, 0, 0);
  return { canvas: out, bounds: [west, south, east, north] };
}
