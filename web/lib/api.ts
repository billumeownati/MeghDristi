/** Cache-Control values (Vercel's edge keeps s-maxage copies; see blueprint section 5.2). */
export const CACHE = {
  cells: "public, s-maxage=86400, stale-while-revalidate=604800",
  latest: "public, s-maxage=300, stale-while-revalidate=600",
  grid: "public, s-maxage=3600, stale-while-revalidate=7200",
} as const;

export function ok(body: unknown, cache: string, source: string): Response {
  return Response.json(body, { headers: { "Cache-Control": cache, "X-Data-Source": source } });
}

/** A failed database call is reported, never cached, and never shows the cause (it could name the host). */
export function dbError(err: unknown): Response {
  console.error("database error:", err instanceof Error ? err.message : "unknown");
  return Response.json({ error: "database unavailable" }, { status: 503, headers: { "Cache-Control": "no-store" } });
}

export function notFound(message: string): Response {
  return Response.json({ error: message }, { status: 404, headers: { "Cache-Control": "no-store" } });
}
