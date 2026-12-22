// Place search and point forecast from Neon. Both need the database: there is no built-in mock for them.
import { getSql } from "./db";
import { MISSING } from "./forecast-data";
import { PointSchema, SearchSchema, type Point, type SearchResult } from "./schema";
import { RISKS } from "./risk";
import { LEADS, VARIABLE_META, VARIABLES } from "./variables";

export class NotConfigured extends Error {}

/** Cells further than this from the query point mean the point is outside the forecast grid (sea, abroad). */
export const MAX_CELL_KM = 35;
const MAX_QUERY_LEN = 60;

/** Lower-case letters, digits and single spaces only, so the text is safe inside a LIKE pattern. */
export function normalizeQuery(raw: string): string {
  return raw
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .slice(0, MAX_QUERY_LEN);
}

/**
 * Typeahead search over states, districts and towns. Ranking: exact name, then prefix, then fuzzy (trigram) match on
 * the name or an alternate spelling such as Calcutta; bigger places first on ties.
 */
export async function searchPlaces(raw: string, limit: number): Promise<SearchResult> {
  const sql = getSql();
  if (!sql) throw new NotConfigured();
  const q = normalizeQuery(raw);
  if (q.length < 2) return { q, results: [] };
  const rows = await sql`
    select * from (
      select p.place_id, p.name, p.kind, s.name as state, d.name as district, p.population,
             st_y(p.geom) as lat, st_x(p.geom) as lon,
             (case when lower(p.name) = ${q} then 3 when lower(p.name) like ${q} || '%' then 2 else 0 end
              + greatest(similarity(p.name, ${q}), word_similarity(${q}, p.alt_names) * 0.8)) as score
      from places p
      left join states s on s.state_id = p.state_id
      left join districts d on d.district_id = p.district_id
      where lower(p.name) like ${q} || '%' or p.name % ${q} or p.alt_names ilike '%' || ${q} || '%'
    ) hits
    where score >= 2 or score >= 0.45
    order by score desc, population desc nulls last, name
    limit ${limit}`;
  return SearchSchema.parse({
    q,
    results: rows.map((r) => ({
      id: Number(r.place_id),
      name: String(r.name),
      kind: r.kind,
      state: r.state ?? null,
      district: r.district ?? null,
      population: r.population == null ? null : Number(r.population),
      lat: Number(Number(r.lat).toFixed(5)),
      lon: Number(Number(r.lon).toFixed(5)),
    })),
  });
}

/** The forecast of the grid cell nearest to (lat, lon), or null when the point is outside the grid. */
export async function pointForecast(lat: number, lon: number): Promise<Point | null> {
  const sql = getSql();
  if (!sql) throw new NotConfigured();
  const leads = [...LEADS];
  // One round trip: nearest cell, the district and state the point itself lies in, and that cell's 2 bytes in every
  // layer of the live issue (forecast_grids.data is Int16 little-endian in cell_id order).
  const rows = await sql`
    with q as (select st_setsrid(st_makepoint(${lon}, ${lat}), 4326) as p),
    c as (
      select cell.cell_id, cell.lat, cell.lon, cell.elevation_m, cell.district_id, cell.state_id,
             st_distance(cell.geom::geography, q.p::geography) / 1000.0 as km
      from cells cell, q
      order by cell.geom <-> q.p
      limit 1
    ),
    here as (
      select d.district_id, d.slug, d.name, d.state_id
      from districts d, q
      where st_covers(d.geom, q.p)
      limit 1
    )
    select c.cell_id, c.lat, c.lon, c.elevation_m, c.km,
           dist.district_id as d_id, dist.slug as d_slug, dist.name as d_name,
           st.state_id as s_id, st.slug as s_slug, st.name as s_name,
           i.issued_at, i.model_version, i.is_mock,
           g.variable, g.lead, g.product, g.scale, g."offset" as off,
           encode(substring(g.data from (2 * c.cell_id + 1) for 2), 'hex') as hex
    from c
    left join here on true
    left join districts dist on dist.district_id = coalesce(here.district_id, c.district_id)
    left join states st on st.state_id = coalesce(here.state_id, c.state_id)
    left join latest_issue i on true
    left join forecast_grids g on g.issue_id = i.issue_id and g.lead = any(${leads}::int[])`;
  const first = rows[0];
  if (!first || Number(first.km) > MAX_CELL_KM) return null;
  if (first.issued_at == null) throw new Error("no live forecast issue");

  const forecast: Record<string, Record<number, Record<string, number | null>>> = {};
  for (const r of rows) {
    if (r.variable == null) continue;
    // hex of a little-endian Int16: bytes "lo hi"
    const hex = String(r.hex);
    let raw = parseInt(hex.slice(2, 4) + hex.slice(0, 2), 16);
    if (raw > 32767) raw -= 65536;
    const value = raw === MISSING ? null : Number((raw * Number(r.scale) + Number(r.off)).toFixed(3));
    const lead = Number(r.lead);
    const slot = ((forecast[r.variable] ??= {})[lead] ??= {});
    slot[String(r.product)] = value;
  }
  const named = (id: unknown, slug: unknown, name: unknown) =>
    id == null ? null : { id: Number(id), slug: String(slug), name: String(name) };

  return PointSchema.parse({
    issue: new Date(first.issued_at).toISOString(),
    modelVersion: String(first.model_version),
    isMock: Boolean(first.is_mock),
    query: { lat, lon },
    cell: {
      id: Number(first.cell_id),
      lat: Number(first.lat),
      lon: Number(first.lon),
      elevationM: first.elevation_m == null ? null : Math.round(Number(first.elevation_m)),
      distanceKm: Number(Number(first.km).toFixed(1)),
    },
    district: named(first.d_id, first.d_slug, first.d_name),
    state: named(first.s_id, first.s_slug, first.s_name),
    units: Object.fromEntries(VARIABLES.map((v) => [v, VARIABLE_META[v].unit])),
    forecast: Object.fromEntries(
      VARIABLES.filter((v) => forecast[v]).map((v) => [
        v,
        leads.filter((lead) => forecast[v][lead]).map((lead) => {
          const s = forecast[v][lead];
          const risk = Object.values(RISKS).find((r) => r.variable === v);
          return {
            lead,
            p10: s.ml_p10 ?? null,
            p50: s.ml_p50 ?? null,
            p90: s.ml_p90 ?? null,
            mean: s.ml_mean ?? null,
            raw: s.ecmwf_raw ?? null,
            risk: risk ? (s[risk.product] ?? null) : null,
          };
        }),
      ]),
    ),
  });
}
