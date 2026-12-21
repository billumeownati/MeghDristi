import type { NextRequest } from "next/server";
import { CACHE, dbError, notFound, ok } from "@/lib/api";
import { loadGrid } from "@/lib/forecast-data";
import { isProduct, isVariable, LEADS } from "@/lib/variables";

export async function GET(req: NextRequest, ctx: RouteContext<"/api/grid/[variable]/[lead]">) {
  const { variable, lead } = await ctx.params;
  const product = req.nextUrl.searchParams.get("product") ?? "ml_p50";
  const leadNum = Number(lead);

  if (!isVariable(variable)) return Response.json({ error: `unknown variable: ${variable}` }, { status: 404 });
  if (!(LEADS as readonly number[]).includes(leadNum)) {
    return Response.json({ error: `lead must be one of ${LEADS.join(",")}` }, { status: 400 });
  }
  if (!isProduct(product)) return Response.json({ error: `unknown product: ${product}` }, { status: 400 });

  try {
    const grid = await loadGrid(variable, leadNum, product);
    if (!grid) return notFound("no such layer in the live forecast");
    return ok(grid.data, CACHE.grid, grid.source);
  } catch (err) {
    return dbError(err);
  }
}
