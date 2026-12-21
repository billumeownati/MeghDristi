import { z } from "zod";
import { LEADS, PRODUCTS, VARIABLES } from "./variables";

/** Response of GET /api/forecast/latest. */
export const ForecastLatestSchema = z.object({
  issue: z.string(),
  modelVersion: z.string(),
  isMock: z.boolean(),
  variables: z.array(z.enum(VARIABLES)),
  leads: z.array(z.number()),
  products: z.array(z.enum(PRODUCTS)),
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
  product: z.enum(PRODUCTS),
  unit: z.string(),
  scale: z.number(),
  offset: z.number(),
  isMock: z.boolean(),
  /** Raw value that marks a cell with no data (absent in older responses). */
  missing: z.number().int().optional(),
  values: z.array(z.number().int()),
});
export type Grid = z.infer<typeof GridSchema>;
