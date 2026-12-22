// Reads the forecast from Neon (schema: src/meghdristi/db/migrations/0001_init.sql). Without DATABASE_URL every loader
// returns the built-in placeholder data from lib/mock.ts, flagged with source "builtin-mock".
import { getSql } from "./db";
import { cells as mockCells, MOCK_ISSUE, mockGrid } from "./mock";
import { CellsSchema, GridSchema, type Cells, type ForecastLatest, type Grid } from "./schema";
import { RISK_IDS, RISKS, type RiskProduct } from "./risk";
import { LEADS, PRODUCTS, VARIABLE_META, VARIABLES, type ProductId, type VariableId } from "./variables";

export type Source = "neon" | "builtin-mock";
/** Int16 value that marks a missing cell in forecast_grids.data. */
export const MISSING = -32768;

export async function loadCells(): Promise<{ data: Cells; source: Source }> {
  const sql = getSql();
  if (!sql) return { data: mockCells, source: "builtin-mock" };
  const rows = await sql`select lat, lon from cells order by cell_id`;
  const data = CellsSchema.parse({
    resolution: 0.25,
    count: rows.length,
    lat: rows.map((r) => Number(r.lat)),
    lon: rows.map((r) => Number(r.lon)),
  });
  return { data, source: "neon" };
}

/** Metadata of the newest live issue, or null when the database has none. */
export async function loadLatest(): Promise<{ data: ForecastLatest; source: Source } | null> {
  const sql = getSql();
  if (!sql) {
    const data: ForecastLatest = {
      issue: MOCK_ISSUE,
      modelVersion: "mock-0",
      isMock: true,
      variables: [...VARIABLES],
      leads: [...LEADS],
      products: [...PRODUCTS],
      productsByVariable: Object.fromEntries(VARIABLES.map((v) => [v, [...PRODUCTS]])),
      risks: [...RISK_IDS],
      rainExpected: false,
    };
    return { data, source: "builtin-mock" };
  }
  const rows = await sql`
    select i.issued_at, i.model_version, i.is_mock,
           array_agg(distinct g.variable) as variables,
           array_agg(distinct g.lead::int) as leads,
           array_agg(distinct g.product) as products,
           array_agg(distinct g.variable || ':' || g.product) as pairs
    from latest_issue i
    join forecast_grids g on g.issue_id = i.issue_id
    group by i.issued_at, i.model_version, i.is_mock`;
  const row = rows[0];
  if (!row) return null;
  const has = <T extends string | number>(list: readonly T[], have: unknown[]) => list.filter((x) => have.includes(x));
  return {
    data: {
      issue: new Date(row.issued_at).toISOString(),
      modelVersion: String(row.model_version),
      isMock: Boolean(row.is_mock),
      // Only what the UI knows how to draw, in its own order (the database may hold more products, e.g. P10/P90).
      variables: has(VARIABLES, row.variables),
      leads: has(LEADS, row.leads),
      products: has(PRODUCTS, row.products),
      productsByVariable: Object.fromEntries(
        has(VARIABLES, row.variables).map((v) => [
          v,
          PRODUCTS.filter((p) => (row.pairs as string[]).includes(`${v}:${p}`)),
        ]),
      ),
      risks: RISK_IDS.filter((id) => (row.pairs as string[]).includes(`${RISKS[id].variable}:${RISKS[id].product}`)),
      rainExpected: (row.pairs as string[]).includes("rain:ml_mean"),
    },
    source: "neon",
  };
}

/** One layer of the newest live issue, or null when it does not exist. */
export async function loadGrid(
  variable: VariableId,
  lead: number,
  product: ProductId | "ml_mean" | RiskProduct,
): Promise<{ data: Grid; source: Source } | null> {
  const sql = getSql();
  if (!sql) return { data: mockGrid(variable, lead, product), source: "builtin-mock" };
  const rows = await sql`
    select i.issued_at, i.is_mock, g.scale, g."offset" as off, g.n_cells, encode(g.data, 'base64') as b64
    from latest_issue i
    join forecast_grids g on g.issue_id = i.issue_id
    where g.variable = ${variable} and g.lead = ${lead} and g.product = ${product}`;
  const row = rows[0];
  if (!row) return null;
  const buf = Buffer.from(String(row.b64), "base64");
  const n = Number(row.n_cells);
  if (buf.length !== 2 * n) throw new Error(`grid blob has ${buf.length} bytes, expected ${2 * n}`);
  const values = new Array<number>(n);
  for (let i = 0; i < n; i++) values[i] = buf.readInt16LE(2 * i);
  const data = GridSchema.parse({
    issue: new Date(row.issued_at).toISOString(),
    variable,
    lead,
    product,
    unit: VARIABLE_META[variable].unit,
    scale: Number(row.scale),
    offset: Number(row.off),
    isMock: Boolean(row.is_mock),
    missing: MISSING,
    values,
  });
  return { data, source: "neon" };
}
