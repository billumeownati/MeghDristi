import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { cache, Suspense } from "react";
import { SiteHeader } from "@/components/SiteHeader";
import { dateLong, dayNumber, issueLabel, leadDate, weekdayShort } from "@/lib/dates";
import { loadDistrict, type DistrictDay } from "@/lib/district";
import { MAX_CELL_KM } from "@/lib/place-data";
import { LEVEL_LABEL, RISKS } from "@/lib/risk";

const load = cache(loadDistrict); // the title and the page ask for the same district

export async function generateMetadata({ params }: PageProps<"/district/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  await connection();
  const d = await load(slug);
  if (!d) return { title: "District not found" };
  if (d.cells === 0) return { title: `${d.name}, ${d.state}` };
  const title = `${d.name}, ${d.state}: 7-day forecast`;
  return {
    title,
    description: `Rain, maximum and minimum temperature and extreme-weather risk for ${d.name} district, ${d.state}.`,
    openGraph: { title, url: `/district/${d.slug}` },
  };
}

const show = (v: number | null, digits = 0) => (v === null ? "–" : v.toFixed(digits));

/** The day's minimum to maximum, placed within the coldest and warmest of the week. */
function Range({ day, lo, hi }: { day: DistrictDay; lo: number; hi: number }) {
  if (day.tmin === null || day.tmax === null || hi <= lo) return null;
  const at = (v: number) => ((v - lo) / (hi - lo)) * 100;
  return (
    <div className="relative h-1.5 w-full rounded-full bg-line" aria-hidden="true">
      <div
        className="absolute h-1.5 rounded-full bg-gradient-to-r from-[#74add1] via-[#fee090] to-[#f46d43]"
        style={{ left: `${at(day.tmin)}%`, width: `${Math.max(3, at(day.tmax) - at(day.tmin))}%` }}
      />
    </div>
  );
}

function Risk({ day }: { day: DistrictDay }) {
  const flagged = (
    [
      [RISKS.heat, day.heat],
      [RISKS.cold, day.cold],
      [RISKS.rain, day.heavyRain],
    ] as const
  ).filter(([, level]) => level >= 1);
  if (flagged.length === 0) return <span className="text-muted">–</span>;
  return flagged.map(([risk, level]) => (
    <span key={risk.id} className="mr-2 inline-flex items-center gap-1 whitespace-nowrap">
      <span className="h-2 w-2 rounded-full" style={{ background: risk.colors[level - 1] }} aria-hidden="true" />
      {risk.label} {LEVEL_LABEL[level].toLowerCase()}
    </span>
  ));
}

async function Forecast({ params }: Pick<PageProps<"/district/[slug]">, "params">) {
  const { slug } = await params;
  await connection();
  const d = await load(slug);
  if (!d) notFound();
  if (d.cells === 0) {
    return (
      <>
        <p className="text-sm text-muted">{d.state}</p>
        <h1 className="mt-1 font-serif text-[34px] font-semibold leading-tight tracking-tight">{d.name}</h1>
        <p className="mt-3 text-muted">
          There is no forecast for this district: our forecast covers no point within {MAX_CELL_KM} km of it.
        </p>
        <p className="mt-6 text-sm font-medium">
          <Link href="/district" className="text-link hover:underline">
            All districts →
          </Link>
        </p>
      </>
    );
  }
  const map = `/?var=rain&lead=1&product=ml_p50&lat=${d.lat}&lon=${d.lon}`;
  const temps = d.days.flatMap((day) => [day.tmin, day.tmax]).filter((v): v is number => v !== null);
  const [lo, hi] = [Math.min(...temps), Math.max(...temps)];
  return (
    <>
      <p className="text-sm text-muted">{d.state}</p>
      <h1 className="mt-1 font-serif text-[34px] font-semibold leading-tight tracking-tight">
        {d.name}: the next seven days
      </h1>
      <p className="mt-3 text-sm text-muted">
        Forecast of {issueLabel(d.issue)}.{" "}
        {d.cells === 1 ? "For the area about 27 km across at or nearest to the district." : "Averaged across the district."}
      </p>
      <div className="mt-6 overflow-x-auto rounded-xl border border-line bg-surface px-4 py-2">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="py-2 pr-3 font-normal">Day</th>
              <th className="py-2 pr-3 text-right font-normal">Min °C</th>
              <th className="w-36 py-2 pr-3 font-normal max-sm:hidden">
                Night to afternoon
              </th>
              <th className="py-2 pr-3 text-right font-normal">Max °C</th>
              <th className="py-2 pr-3 text-right font-normal">Rain mm</th>
              <th className="py-2 pr-4 text-right font-normal max-sm:hidden">Wettest part</th>
              <th className="py-2 font-normal">
                Risk <span className="max-sm:hidden">anywhere in the district</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {d.days.map((day) => {
              const date = leadDate(d.issue, day.lead);
              return (
                <tr key={day.lead} className="border-b border-line align-top last:border-b-0">
                  <th scope="row" className="whitespace-nowrap py-2 pr-3 text-left font-medium">
                    {day.lead === 0 || !date ? (
                      day.lead === 0 ? "Today" : `Day ${day.lead}`
                    ) : (
                      <>
                        <span className="sm:hidden">{`${weekdayShort(date)} ${dayNumber(date)}`}</span>
                        <span className="max-sm:hidden">{dateLong(date)}</span>
                      </>
                    )}
                  </th>
                  <td className="py-2 pr-3 text-right tabular-nums text-muted">{show(day.tmin)}</td>
                  <td className="py-2 pr-3 align-middle max-sm:hidden">
                    <Range day={day} lo={lo} hi={hi} />
                  </td>
                  <td className="py-2 pr-3 text-right font-semibold tabular-nums">{show(day.tmax)}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">{show(day.rain, 1)}</td>
                  <td className="py-2 pr-4 text-right tabular-nums text-muted max-sm:hidden">{show(day.rainMax, 1)}</td>
                  <td className="py-2">
                    <Risk day={day} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-xs leading-relaxed text-muted">
        {d.rawTemperature
          ? "Temperatures are from the European weather centre (ECMWF): much of this district is above 1,000 m, where we do not correct them. "
          : "Today is the forecast of the European weather centre (ECMWF); from tomorrow our model adjusts temperature and rain using past measurements from the India Meteorological Department. "}
        Rain is the average amount we expect. Risk is a research estimate, not a warning; for official warnings see the India
        Meteorological Department.
      </p>
      <p className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
        <Link href={map} className="text-link hover:underline">
          See it on the map →
        </Link>
        <Link href="/research" className="text-link hover:underline">
          How good is the forecast? →
        </Link>
      </p>
    </>
  );
}

export default function DistrictPage({ params }: PageProps<"/district/[slug]">) {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <SiteHeader active="districts" />
      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6">
        <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
          <Forecast params={params} />
        </Suspense>
      </main>
    </div>
  );
}
