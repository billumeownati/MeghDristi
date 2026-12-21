import { connection } from "next/server";
import { CACHE, dbError, ok } from "@/lib/api";
import { loadCells } from "@/lib/forecast-data";

// Grid geometry only changes if the grid does, so let the edge keep it for a day.
export async function GET() {
  await connection(); // read the database per request, never bake its content into the build
  try {
    const { data, source } = await loadCells();
    return ok(data, CACHE.cells, source);
  } catch (err) {
    return dbError(err);
  }
}
