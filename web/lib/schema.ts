import { z } from "zod";
import { RISK_IDS, RISK_PRODUCTS } from "./risk";
import { LEADS, PRODUCTS, VARIABLES } from "./variables";

/** Response of GET /api/forecast/latest. */
export const ForecastLatestSchema = z.object({
  issue: z.string(),
  modelVersion: z.string(),
  isMock: z.boolean(),
  variables: z.array(z.enum(VARIABLES)),
  leads: z.array(z.number()),
  products: z.array(z.enum(PRODUCTS)),
  /** Which products exist for each variable (rh, wind and pressure have no MeghDristi model yet). */
  productsByVariable: z.partialRecord(z.enum(VARIABLES), z.array(z.enum(PRODUCTS))),
  /** Risk layers this issue has (none for issues published before the risk layer existed). */
  risks: z.array(z.enum(RISK_IDS)).default([]),
  /** This issue has expected rainfall (issues published before it show the median). */
  rainExpected: z.boolean().default(false),
});
export type ForecastLatest = z.infer<typeof ForecastLatestSchema>;

/** Response of GET /api/cells (grid geometry, fixed between pipeline runs). */
export const CellsSchema = z.object({
  resolution: z.number(),
  count: z.number(),
  lat: z.array(z.number()),
  lon: z.array(z.number()),
});
export type Cells = z.infer<typeof CellsSchema>;

/** Response of GET /api/grid/{variable}/{lead}: one Int16-packed value per cell, in `cells` order. */
export const GridSchema = z.object({
  issue: z.string(),
  variable: z.enum(VARIABLES),
  lead: z.number().refine((n) => (LEADS as readonly number[]).includes(n)),
  // "ml_mean" is the expected rainfall: the MeghDristi rain layer where the issue has it.
  product: z.enum([...PRODUCTS, "ml_mean", ...RISK_PRODUCTS]),
  unit: z.string(),
  scale: z.number(),
  offset: z.number(),
  isMock: z.boolean(),
  /** Raw value that marks a cell with no data (absent in older responses). */
  missing: z.number().int().optional(),
  values: z.array(z.number().int()),
});
export type Grid = z.infer<typeof GridSchema>;

/** One hit of GET /api/search. */
export const PlaceSchema = z.object({
  id: z.number().int(),
  name: z.string(),
  kind: z.enum(["state", "district", "city", "town", "village"]),
  state: z.string().nullable(),
  district: z.string().nullable(),
  population: z.number().nullable(),
  lat: z.number(),
  lon: z.number(),
});
export type Place = z.infer<typeof PlaceSchema>;

export const SearchSchema = z.object({ q: z.string(), results: z.array(PlaceSchema) });
export type SearchResult = z.infer<typeof SearchSchema>;

const NamedSchema = z.object({ id: z.number().int(), slug: z.string(), name: z.string() });

/** One lead of one variable at a point: P10/P50/P90 from the ML model (and the mean for rain), and the raw ECMWF value. Null = missing. */
export const PointLeadSchema = z.object({
  lead: z.number().int(),
  p10: z.number().nullable(),
  p50: z.number().nullable(),
  p90: z.number().nullable(),
  /** Expected rainfall; absent for other variables. */
  mean: z.number().nullable().optional(),
  raw: z.number().nullable(),
  /** Risk level 0-3 of the hazard read from this variable (tmax heat, tmin cold, rain), where there is one. */
  risk: z.number().nullable().optional(),
});
export type PointLead = z.infer<typeof PointLeadSchema>;

/** Response of GET /api/point?lat=&lon=. */
export const PointSchema = z.object({
  issue: z.string(),
  modelVersion: z.string(),
  isMock: z.boolean(),
  query: z.object({ lat: z.number(), lon: z.number() }),
  cell: z.object({
    id: z.number().int(),
    lat: z.number(),
    lon: z.number(),
    elevationM: z.number().nullable(),
    distanceKm: z.number(),
  }),
  district: NamedSchema.nullable(),
  state: NamedSchema.nullable(),
  units: z.record(z.string(), z.string()),
  forecast: z.record(z.string(), z.array(PointLeadSchema)),
});
export type Point = z.infer<typeof PointSchema>;
