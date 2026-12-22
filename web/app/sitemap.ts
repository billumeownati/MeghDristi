import type { MetadataRoute } from "next";
import { connection } from "next/server";
import { listDistricts } from "@/lib/district";

const SITE = "https://meghdristi.debz.in";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection(); // the district list comes from the database
  const districts = await listDistricts().catch(() => []); // the fixed pages stay listed if it is down
  return [
    { url: `${SITE}/`, changeFrequency: "daily" },
    { url: `${SITE}/research`, changeFrequency: "monthly" },
    { url: `${SITE}/climate`, changeFrequency: "monthly" },
    { url: `${SITE}/accuracy`, changeFrequency: "daily" },
    { url: `${SITE}/district`, changeFrequency: "monthly" },
    ...districts.map((d) => ({ url: `${SITE}/district/${d.slug}`, changeFrequency: "daily" as const })),
  ];
}
