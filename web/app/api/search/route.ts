import type { NextRequest } from "next/server";
import { connection } from "next/server";
import { dbError } from "@/lib/api";
import { NotConfigured, searchPlaces } from "@/lib/place-data";

const DEFAULT_LIMIT = 8;
const MAX_LIMIT = 20;

// GET /api/search?q=kolk&limit=8  ->  { q, results: [{ id, name, kind, state, district, population, lat, lon }] }
// Place names come from GeoNames (CC BY 4.0) and the district and state boundary files.
export async function GET(req: NextRequest) {
  await connection();
  const q = req.nextUrl.searchParams.get("q") ?? "";
  const limit = Number(req.nextUrl.searchParams.get("limit") ?? DEFAULT_LIMIT);
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_LIMIT) {
    return Response.json({ error: `limit must be a whole number from 1 to ${MAX_LIMIT}` }, { status: 400 });
  }
  if (q.length > 200) return Response.json({ error: "q is too long" }, { status: 400 });
  try {
    const body = await searchPlaces(q, limit);
    return Response.json(body, {
      headers: { "Cache-Control": "public, s-maxage=86400, stale-while-revalidate=604800", "X-Data-Source": "neon" },
    });
  } catch (err) {
    if (err instanceof NotConfigured) return Response.json({ error: "search needs the database" }, { status: 503 });
    return dbError(err);
  }
}
