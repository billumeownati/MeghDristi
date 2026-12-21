import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "MeghDristi",
    short_name: "MeghDristi",
    description: "India weather and extreme-risk map",
    start_url: "/",
    display: "standalone",
    background_color: "#070d1a",
    theme_color: "#070d3a",
    icons: [
      { src: "/icon.svg", sizes: "any", type: "image/svg+xml" },
      { src: "/apple-icon", sizes: "180x180", type: "image/png" },
    ],
  };
}
