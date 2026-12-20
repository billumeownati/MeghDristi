import { MOCK_ISSUE } from "@/lib/mock";
import type { ForecastLatest } from "@/lib/schema";
import { LEADS, PRODUCTS, VARIABLES } from "@/lib/variables";

export async function GET() {
  const body: ForecastLatest = {
    issue: MOCK_ISSUE,
    modelVersion: "mock-0",
    isMock: true,
    variables: [...VARIABLES],
    leads: [...LEADS],
    products: [...PRODUCTS],
  };
  return Response.json(body, { headers: { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600" } });
}
