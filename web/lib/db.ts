import { neon } from "@neondatabase/serverless";

/**
 * SQL client over Neon's HTTP endpoint (one request per query, no connection to keep alive).
 * Returns null when DATABASE_URL is not set, so the site keeps serving the built-in placeholder data until the
 * database is wired in. The string is a secret: it lives only in Vercel's environment variables or web/.env.local.
 * Use a read-only role; these routes only ever SELECT.
 */
export function getSql() {
  const url = process.env.DATABASE_URL;
  return url ? neon(url) : null;
}
