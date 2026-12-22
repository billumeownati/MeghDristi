import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { AccuracyView } from "@/components/accuracy/AccuracyView";
import { SiteHeader } from "@/components/SiteHeader";
import { loadAccuracy } from "@/lib/accuracy";

export const metadata: Metadata = {
  title: "How accurate were we?",
  description: "MeghDristi's past forecasts compared with what the India Meteorological Department then measured.",
  openGraph: { title: "How accurate were we? · MeghDristi", url: "/accuracy" },
};

async function Scores() {
  await connection(); // the scores change daily, so never bake them into the build
  return <AccuracyView live={await loadAccuracy()} />;
}

export default function AccuracyPage() {
  return (
    <div className="min-h-dvh bg-paper text-ink">
      <SiteHeader active="accuracy" />
      <main className="mx-auto max-w-3xl px-4 pb-20 pt-10 sm:px-6">
        <h1 className="font-serif text-[34px] font-semibold leading-tight tracking-tight text-balance">How accurate were we?</h1>
        <p className="mb-6 mt-3 text-muted">
          We keep our forecasts and later compare them with what the India Meteorological Department measured. Here is how
          far off we were, next to the forecast we start from, made by the European weather centre (ECMWF).
        </p>
        <Suspense fallback={<AccuracyView live={undefined} />}>
          <Scores />
        </Suspense>
      </main>
    </div>
  );
}
