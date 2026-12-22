const IST_OFFSET_MS = 5.5 * 3600 * 1000;

/** Calendar day of a forecast lead: the issue's Indian date plus `lead` days (day 0 is the issue day). */
export function leadDate(issueIso: string | undefined, lead: number): Date | null {
  if (!issueIso) return null;
  const t = Date.parse(issueIso);
  if (Number.isNaN(t)) return null;
  const ist = new Date(t + IST_OFFSET_MS);
  return new Date(Date.UTC(ist.getUTCFullYear(), ist.getUTCMonth(), ist.getUTCDate() + lead));
}

const fmt = (opts: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-IN", { ...opts, timeZone: "UTC" });
const WEEKDAY = fmt({ weekday: "short" });
const DAY = fmt({ day: "numeric" });
const LONG = fmt({ weekday: "long", day: "numeric", month: "long" });
const ISSUE = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "Asia/Kolkata",
});

const DAY_MONTH = fmt({ weekday: "short", day: "numeric", month: "short" });
const MONTH_YEAR = fmt({ month: "long", year: "numeric" });

/** "Tue, 22 Dec" */
export const dayMonth = (d: Date) => DAY_MONTH.format(d);
/** "August 2025" */
export const monthYear = (d: Date) => MONTH_YEAR.format(d);
export const weekdayShort = (d: Date) => WEEKDAY.format(d);
export const dayNumber = (d: Date) => DAY.format(d);
export const dateLong = (d: Date) => LONG.format(d);

/** "21 Dec 2026, 00:00 IST" */
export function issueLabel(issueIso: string | undefined): string | null {
  if (!issueIso) return null;
  const t = Date.parse(issueIso);
  return Number.isNaN(t) ? null : `${ISSUE.format(new Date(t))} IST`;
}
