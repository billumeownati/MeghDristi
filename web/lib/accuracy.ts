// How past forecasts did against what was then measured: the `verification` table the daily job fills.
import { getSql } from "@/lib/db";

/** How many of the most recent checked days the page covers. */
export const WINDOW_DAYS = 30;

/** One day, measure and days-ahead, across India. `raw` marks the uncorrected European forecast. */
export interface ScoreRow {
  date: string;
  variable: string;
  lead: number;
  raw: boolean;
  n: number;
  rmse: number;
  bias: number;
  coverage: number | null;
}

export interface LiveScores {
  /** Date of the first published forecast. */
  started: string | null;
  rows: ScoreRow[];
}

/** Null when there is no database or it cannot be read: the page then says so instead of failing. */
export async function loadAccuracy(): Promise<LiveScores | null> {
  const sql = getSql();
  if (!sql) return null;
  try {
    const [first, rows] = await Promise.all([
      sql`select to_char(min(issued_at) at time zone 'Asia/Kolkata', 'YYYY-MM-DD') as day
          from forecast_issues where not is_mock and status in ('live', 'retired')`,
      sql`select to_char(valid_date, 'YYYY-MM-DD') as date, variable, lead::int as lead,
                 (model_version = 'ecmwf_raw') as raw, sum(n)::int as n,
                 sqrt(sum(n * rmse::float8 * rmse) / sum(n))::float8 as rmse,
                 (sum(n * bias::float8) / sum(n))::float8 as bias,
                 (sum(n * coverage::float8) / sum(n))::float8 as coverage
          from verification
          where region = 'india' and n > 0
            and valid_date > (select max(valid_date) from verification) - ${WINDOW_DAYS}::int
          group by 1, 2, 3, 4
          order by 1 desc`,
    ]);
    return { started: (first[0]?.day as string | null) ?? null, rows: rows as ScoreRow[] };
  } catch (error) {
    console.error("accuracy: could not read the scores", error instanceof Error ? error.message : error);
    return null;
  }
}
