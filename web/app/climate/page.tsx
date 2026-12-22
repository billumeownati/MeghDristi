import type { Metadata } from "next";
import Link from "next/link";
import { Explorer } from "@/components/climate/Explorer";
import { PageHeader } from "@/components/PageHeader";

export const metadata: Metadata = {
  title: "Climate trends",
  description:
    "How rainfall, temperature and humid heat have changed across India: a map of the trend in every grid cell, from the IMD record and the ERA5-Land reanalysis.",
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
      <PageHeader section="Climate" href="/climate" />
      <main className="mx-auto max-w-3xl px-5 pb-20 pt-10">
        <h1 className="font-serif text-4xl font-semibold leading-tight tracking-tight">How India&apos;s rain and heat have changed</h1>
        <p className="mb-8 mt-4 font-serif text-lg leading-relaxed text-muted">
          Choose a measure to see how it has changed per decade in each part of the country. These are records of the past,
          not a projection of the future.
        </p>

        <Explorer />

        <section className="mt-12 border-t border-line pt-6 text-sm leading-relaxed text-muted">
          <h2 className="text-[15px] font-semibold text-ink">How to read this</h2>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            <li>
              The trend is the typical change from one year to another (Sen&apos;s slope). A trend is called clear when a test that
              allows for slow swings (modified Mann-Kendall) rules out chance; on the map, a false discovery rate of 10% also
              allows for testing thousands of cells.
            </li>
            <li>
              The rain and temperature records are built from stations whose number has changed over the years, and some rises
              happen as a step rather than steadily. Read a single cell with caution.
            </li>
            <li>
              Very heavy rain is a warning example. In the gauge record, days of 100 mm or more in central India became more
              frequent, but in one step in the 1970s with no trend since, and the reanalysis shows no such rise. Treat the maps
              of very wet days and the wettest day with the same doubt.
            </li>
            <li>
              Humid heat comes from a reanalysis (a weather model constrained by observations) and starts in 1980. It is an
              estimate, not a thermometer reading, and it is shown only below 1,000 m.
            </li>
          </ul>
          <p className="mt-4">
            Data: India Meteorological Department gridded rainfall and temperature; ERA5-Land, contains modified Copernicus
            Climate Change Service information. Boundaries: Survey of India, via the National Water Data Portal. Methods and
            the extreme-rain analysis are in the{" "}
            <Link href="/research" className="text-accent hover:underline">
              research note
            </Link>
            .
          </p>
        </section>
      </main>
    </div>
  );
}
