import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { SiteHeader } from "@/components/SiteHeader";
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
  const groups = [...states].map(([state, list]) => (
    <details key={state} className="group border-b border-line px-4 py-3 last:border-b-0">
      <summary className="flex cursor-pointer select-none list-none items-center justify-between gap-3 font-semibold">
        <span>
          {state} <span className="text-sm font-normal text-muted">· {list.length} {list.length === 1 ? "district" : "districts"}</span>
        </span>
        <span className="text-muted transition-transform group-open:rotate-90" aria-hidden="true">
          ›
        </span>
      </summary>
      <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 pb-1 text-sm sm:grid-cols-3 lg:grid-cols-4">
        {list.map((d) => (
          <li key={d.slug}>
            <Link href={`/district/${d.slug}`} prefetch={false} className="text-link hover:underline">
              {d.name}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  ));
  return <div className="overflow-hidden rounded-xl border border-line bg-surface">{groups}</div>;
}

export default function DistrictsPage() {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <SiteHeader active="districts" />
      <main className="mx-auto max-w-4xl px-4 pb-20 pt-10 sm:px-6">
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
