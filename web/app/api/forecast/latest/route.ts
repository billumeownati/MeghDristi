import { connection } from "next/server";
import { CACHE, dbError, ok } from "@/lib/api";
import { loadLatest } from "@/lib/forecast-data";

export async function GET() {
  await connection();
  try {
    const latest = await loadLatest();
    if (!latest) return Response.json({ error: "no live forecast issue" }, { status: 503, headers: { "Cache-Control": "no-store" } });
    return ok(latest.data, CACHE.latest, latest.source);
  } catch (err) {
    return dbError(err);
  }
}
