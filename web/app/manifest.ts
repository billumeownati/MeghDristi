import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "MeghDristi",
    short_name: "MeghDristi",
    description: "India weather and extreme-risk map",
    start_url: "/",
    display: "standalone",
    background_color: "#f7f4ec",
    theme_color: "#17233b",
    icons: [
      { src: "/icon.svg", sizes: "any", type: "image/svg+xml" },
      { src: "/apple-icon", sizes: "180x180", type: "image/png" },
    ],
  };
}
