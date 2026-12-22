import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { cache, Suspense } from "react";
import { PageHeader } from "@/components/PageHeader";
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
          There is no forecast for this district: the forecast grid has no cell within {MAX_CELL_KM} km of it.
        </p>
        <p className="mt-6 text-sm font-medium">
          <Link href="/district" className="text-accent hover:underline">
            All districts →
          </Link>
        </p>
      </>
    );
  }
  const map = `/?var=rain&lead=1&product=ml_p50&lat=${d.lat}&lon=${d.lon}`;
  return (
    <>
      <p className="text-sm text-muted">{d.state}</p>
      <h1 className="mt-1 font-serif text-[34px] font-semibold leading-tight tracking-tight">
        {d.name}: the next seven days
      </h1>
      <p className="mt-3 text-sm text-muted">
        Issued {issueLabel(d.issue)}.{" "}
        {d.cells === 1
          ? "From the one grid cell, about 27 km across, that covers or is nearest to the district."
          : `Averages over ${d.cells} grid cells, each about 27 km across.`}
      </p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="py-2 pr-3 font-normal">Day</th>
              <th className="py-2 pr-3 text-right font-normal">Max °C</th>
              <th className="py-2 pr-3 text-right font-normal">Min °C</th>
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
                <tr key={day.lead} className="border-b border-line align-top">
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
                  <td className="py-2 pr-3 text-right tabular-nums">{show(day.tmax)}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">{show(day.tmin)}</td>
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
          ? "Temperatures are ECMWF's as issued: much of this district is above 1,000 m, where there is no corrected value. "
          : "Today is ECMWF's forecast as issued; from tomorrow the temperatures and rain are corrected by a model trained on IMD observations. "}
        Rain is the expected amount. Risk is a research estimate, not a warning; for warnings see IMD.
      </p>
      <p className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
        <Link href={map} className="text-accent hover:underline">
          See it on the map →
        </Link>
        <Link href="/research" className="text-accent hover:underline">
          How good is the forecast? →
        </Link>
      </p>
    </>
  );
}

export default function DistrictPage({ params }: PageProps<"/district/[slug]">) {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <PageHeader section="Districts" href="/district" />
      <main className="mx-auto max-w-3xl px-5 pb-20 pt-10">
        <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
          <Forecast params={params} />
        </Suspense>
      </main>
    </div>
  );
}
