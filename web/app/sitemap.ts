import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: "https://meghdristi.debz.in/", changeFrequency: "daily" },
    { url: "https://meghdristi.debz.in/research", changeFrequency: "monthly" },
  ];
}
