import type { Metadata } from "next";
import Link from "next/link";
import { Explorer } from "@/components/climate/Explorer";
import { SiteHeader } from "@/components/SiteHeader";

export const metadata: Metadata = {
  title: "Climate trends",
  description:
    "How rainfall, temperature and humid heat have changed across India, place by place, from India Meteorological Department records and ERA5-Land.",
  openGraph: {
    title: "How India's rain and heat have changed",
    description: "A map of long-term trends in rainfall, temperature and humid heat for every part of India.",
    url: "/climate",
  },
  twitter: {
    title: "How India's rain and heat have changed",
    description: "A map of long-term trends in rainfall, temperature and humid heat for every part of India.",
  },
};

export default function ClimatePage() {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <SiteHeader active="climate" />
      <main className="mx-auto max-w-6xl px-4 pb-20 pt-10 sm:px-6">
        <h1 className="font-serif text-4xl font-semibold leading-tight tracking-tight">How India&apos;s rain and heat have changed</h1>
        <p className="mb-8 mt-4 max-w-3xl font-serif text-lg leading-relaxed text-muted">
          Choose a measure to see how it has changed per decade in each part of the country. These are records of the past,
          not a projection of the future.
        </p>

        <Explorer />

        <section className="mt-12 max-w-3xl border-t border-line pt-6 text-sm leading-relaxed text-muted">
          <h2 className="text-[17px] font-semibold text-ink">How to read this</h2>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            <li>
              The trend is the typical change from year to year, worked out so that a few unusual years do not distort it. We call
              it clear when it is unlikely to be chance, even allowing for slow natural swings; on the map we also allow for the
              fact that thousands of places are tested at once.
            </li>
            <li>
              The rain and temperature records are built from stations whose number has changed over the years, and some rises
              happen as a step rather than steadily. Read a single cell with caution.
            </li>
            <li>
              Very heavy rain is a warning example. In the rain-gauge records, days of 100 mm or more in central India became
              more frequent, but in one step in the 1970s with no trend since, and ERA5-Land shows no such rise. Treat the maps
              of very wet days and the wettest day with the same doubt.
            </li>
            <li>
              Humid heat is measured by the wet-bulb temperature, which combines heat and humidity: the higher it is, the less
              sweating cools you. It comes from ERA5-Land, a reconstruction of past weather from a weather model and observations.
              It starts in 1980, is an estimate rather than a thermometer reading, and is shown only below 1,000 m.
            </li>
          </ul>
          <p className="mt-4">
            Data: India Meteorological Department gridded rainfall and temperature; ERA5-Land, contains modified Copernicus
            Climate Change Service information. Boundaries: Survey of India, via the National Water Data Portal. Methods and
            the extreme-rain analysis are in the{" "}
            <Link href="/research" className="text-link hover:underline">
              research note
            </Link>
            .
          </p>
        </section>
      </main>
    </div>
  );
}
