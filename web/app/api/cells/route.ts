import { cells } from "@/lib/mock";

// Grid geometry only changes if the grid does, so let the edge keep it for a day.
export async function GET() {
  return Response.json(cells, { headers: { "Cache-Control": "public, s-maxage=86400, stale-while-revalidate=604800" } });
}
