import type { NextRequest } from "next/server";
import { mockGrid } from "@/lib/mock";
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

  return Response.json(mockGrid(variable, leadNum, product), {
    headers: { "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=7200" },
  });
}
