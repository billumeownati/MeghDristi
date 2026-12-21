import type { NextRequest } from "next/server";
import { connection } from "next/server";
import { CACHE, dbError, notFound, ok } from "@/lib/api";
import { NotConfigured, pointForecast } from "@/lib/place-data";

// Rough box around India's land and territorial waters; anything outside is rejected before touching the database.
const BOX = { south: 5, north: 38, west: 66, east: 100 };

function num(v: string | null): number | null {
  if (v === null || v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

// GET /api/point?lat=22.57&lon=88.36  ->  7-day forecast of the nearest grid cell, with P10/P50/P90 and raw ECMWF.
export async function GET(req: NextRequest) {
  await connection();
  const lat = num(req.nextUrl.searchParams.get("lat"));
  const lon = num(req.nextUrl.searchParams.get("lon"));
  if (lat === null || lon === null) return Response.json({ error: "lat and lon are required numbers" }, { status: 400 });
  if (lat < BOX.south || lat > BOX.north || lon < BOX.west || lon > BOX.east) {
    return Response.json({ error: "point is outside India" }, { status: 400 });
  }
  // Three decimals is about 100 m: plenty for a 0.25 degree grid, and it keeps edge-cache keys few.
  const rlat = Math.round(lat * 1000) / 1000;
  const rlon = Math.round(lon * 1000) / 1000;
  try {
    const point = await pointForecast(rlat, rlon);
    if (!point) return notFound("no forecast cell near this point (outside the land grid)");
    return ok(point, CACHE.latest, "neon");
  } catch (err) {
    if (err instanceof NotConfigured) return Response.json({ error: "point forecast needs the database" }, { status: 503 });
    return dbError(err);
  }
}
