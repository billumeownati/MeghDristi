// District pages: the live forecast averaged over the grid cells of one district.
import { getSql } from "./db";
import { MISSING } from "./forecast-data";
import { MAX_CELL_KM } from "./place-data";

export interface DistrictName {
  slug: string;
  name: string;
  state: string;
}

/** One layer of the live issue, cut down to the district's cells. */
export interface Layer {
  variable: string;
  lead: number;
  product: string;
  scale: number;
  offset: number;
  /** Int16 little-endian, two bytes per cell, as hex. */
  hex: string;
}

export interface DistrictDay {
  lead: number;
  tmax: number | null;
  tmin: number | null;
  /** Average over the district, and the wettest grid cell in it, mm. */
  rain: number | null;
  rainMax: number | null;
  /** Highest risk level (0-3) of any cell, per hazard. */
  heat: number;
  cold: number;
  heavyRain: number;
}

export interface District extends DistrictName {
  lat: number;
  lon: number;
  /** Zero where the forecast grid has no cell on or near the district (island districts); there are no days then. */
  cells: number;
  issue: string;
  /** True when too little of the district has a MeghDristi temperature, so ECMWF's is shown from tomorrow on. */
  rawTemperature: boolean;
  days: DistrictDay[];
}

export function decode(layer: Layer): number[] {
  const out: number[] = [];
  for (let i = 0; i + 4 <= layer.hex.length; i += 4) {
    let raw = parseInt(layer.hex.slice(i + 2, i + 4) + layer.hex.slice(i, i + 2), 16);
    if (raw > 32767) raw -= 65536;
    if (raw !== MISSING) out.push(raw * layer.scale + layer.offset);
  }
  return out;
}

const mean = (v: number[]) => (v.length ? v.reduce((a, b) => a + b, 0) / v.length : null);
const highest = (v: number[]) => (v.length ? Math.max(...v) : null);

/**
 * District values per day. Temperature is MeghDristi's median where at least half the cells have one (there is none
 * above 1,000 m), otherwise ECMWF's; day 0 is always ECMWF. Rain is the expected amount (the median in old issues).
 */
export function summarise(layers: Layer[], cells: number): { days: DistrictDay[]; rawTemperature: boolean } {
  const values = new Map(layers.map((l) => [`${l.variable}/${l.lead}/${l.product}`, decode(l)]));
  const get = (variable: string, lead: number, ...products: string[]) => {
    for (const p of products) {
      const v = values.get(`${variable}/${lead}/${p}`);
      if (v?.length) return v;
    }
    return [];
  };
  const leads = [...new Set(layers.map((l) => l.lead))].sort((a, b) => a - b);
  const enough = (v: number[]) => v.length * 2 >= cells;
  const rawTemperature = leads.some((lead) => lead > 0 && !enough(get("tmax", lead, "ml_p50")));
  const temperature = (variable: string, lead: number) =>
    mean(lead === 0 || rawTemperature ? get(variable, lead, "ecmwf_raw") : get(variable, lead, "ml_p50"));
  const days = leads.map((lead) => {
    const rain = get("rain", lead, "ml_mean", "ml_p50", "ecmwf_raw");
    return {
      lead,
      tmax: temperature("tmax", lead),
      tmin: temperature("tmin", lead),
      rain: mean(rain),
      rainMax: highest(rain),
      heat: Math.round(highest(get("tmax", lead, "risk_heat")) ?? 0),
      cold: Math.round(highest(get("tmin", lead, "risk_cold")) ?? 0),
      heavyRain: Math.round(highest(get("rain", lead, "risk_rain")) ?? 0),
    };
  });
  return { days, rawTemperature };
}

/** Every district with its state, ordered for the index page. Empty without a database. */
export async function listDistricts(): Promise<DistrictName[]> {
  const sql = getSql();
  if (!sql) return [];
  const rows = await sql`
    select d.slug, d.name, s.name as state from districts d join states s on s.state_id = d.state_id
    order by s.name, d.name`;
  return rows.map((r) => ({ slug: String(r.slug), name: String(r.name), state: String(r.state) }));
}

/** The district itself when no cell can stand for it; null when there is no such district or no live issue. */
async function offGrid(slug: string): Promise<District | null> {
  const sql = getSql();
  if (!sql) return null;
  const [d] = await sql`
    select d.slug, d.name, s.name as state,
           st_y(st_pointonsurface(d.geom)) as lat, st_x(st_pointonsurface(d.geom)) as lon,
           exists (
             select 1 from cells c
             where c.district_id = d.district_id
                or st_distancesphere(c.geom, st_pointonsurface(d.geom)) <= ${MAX_CELL_KM * 1000}
           ) as covered
    from districts d join states s on s.state_id = d.state_id
    where d.slug = ${slug}`;
  if (!d || d.covered) return null;
  return {
    slug: String(d.slug),
    name: String(d.name),
    state: String(d.state),
    lat: Number(Number(d.lat).toFixed(4)),
    lon: Number(Number(d.lon).toFixed(4)),
    cells: 0,
    issue: "",
    rawTemperature: false,
    days: [],
  };
}

export async function loadDistrict(slug: string): Promise<District | null> {
  const sql = getSql();
  if (!sql || !/^[a-z0-9-]{1,80}$/.test(slug)) return null;
  // A district too small to hold a cell centre uses the cell nearest to it, if that is close enough to stand for it.
  const rows = await sql`
    with d as (
      select d.district_id, d.slug, d.name, s.name as state, st_pointonsurface(d.geom) as p
      from districts d join states s on s.state_id = d.state_id
      where d.slug = ${slug}
    ),
    inside as (select c.cell_id from cells c, d where c.district_id = d.district_id),
    mine as (
      select cell_id from inside
      union all
      (select c.cell_id from cells c, d
       where not exists (select 1 from inside) and st_distancesphere(c.geom, d.p) <= ${MAX_CELL_KM * 1000}
       order by c.geom <-> d.p limit 1)
    )
    select d.slug, d.name, d.state, st_y(d.p) as lat, st_x(d.p) as lon, i.issued_at,
           (select count(*) from mine) as cells,
           g.variable, g.lead, g.product, g.scale, g."offset" as off,
           encode(string_agg(substring(g.data from (2 * mine.cell_id + 1) for 2), ''::bytea order by mine.cell_id), 'hex') as hex
    from d
    cross join latest_issue i
    join forecast_grids g on g.issue_id = i.issue_id
    cross join mine
    where g.variable in ('tmax', 'tmin', 'rain')
    group by d.slug, d.name, d.state, d.p, i.issued_at, g.variable, g.lead, g.product, g.scale, g."offset"`;
  const first = rows[0];
  if (!first) return offGrid(slug);
  const cells = Number(first.cells);
  const layers: Layer[] = rows.map((r) => ({
    variable: String(r.variable),
    lead: Number(r.lead),
    product: String(r.product),
    scale: Number(r.scale),
    offset: Number(r.off),
    hex: String(r.hex),
  }));
  return {
    slug: String(first.slug),
    name: String(first.name),
    state: String(first.state),
    lat: Number(Number(first.lat).toFixed(4)),
    lon: Number(Number(first.lon).toFixed(4)),
    cells,
    issue: new Date(first.issued_at).toISOString(),
    ...summarise(layers, cells),
  };
}
