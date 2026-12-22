import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { PageHeader } from "@/components/PageHeader";
import { listDistricts, type DistrictName } from "@/lib/district";

export const metadata: Metadata = {
  title: "Weather by district",
  description: "Seven-day weather forecast and extreme-weather risk for every district of India.",
};

async function List() {
  await connection(); // read the database per request, never bake its content into the build
  const districts = await listDistricts();
  if (districts.length === 0) return <p className="text-sm text-muted">The district list is not available right now.</p>;
  const states = new Map<string, DistrictName[]>();
  for (const d of districts) states.set(d.state, [...(states.get(d.state) ?? []), d]);
  return [...states].map(([state, list]) => (
    <details key={state} className="group border-b border-line py-3">
      <summary className="cursor-pointer select-none font-medium">
        {state} <span className="text-sm font-normal text-muted">· {list.length}</span>
      </summary>
      <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm sm:grid-cols-3">
        {list.map((d) => (
          <li key={d.slug}>
            <Link href={`/district/${d.slug}`} prefetch={false} className="text-accent hover:underline">
              {d.name}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  ));
}

export default function DistrictsPage() {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <PageHeader section="Districts" href="/district" />
      <main className="mx-auto max-w-3xl px-5 pb-20 pt-10">
        <h1 className="font-serif text-[34px] font-semibold leading-tight tracking-tight">Weather by district</h1>
        <p className="mb-6 mt-3 text-muted">
          Seven days ahead for each district, from the same forecast as the map. District boundaries are Survey of
          India&apos;s, from the National Water Data Portal.
        </p>
        <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
          <List />
        </Suspense>
      </main>
    </div>
  );
}
