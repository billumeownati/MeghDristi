import { OG_SIZE, ogImage } from "@/lib/og";

export const alt = "MeghDristi: a 7-day weather forecast map of India, adjusted with machine learning";
export const size = OG_SIZE;
export const contentType = "image/png";

export default function Image() {
  return ogImage({
    kicker: "India weather & risk map",
    title: "India's 7-day forecast, adjusted with machine learning",
    subtitle: "Temperature, rain, humidity, wind and pressure on one map, with an uncertainty band for every place.",
    chips: ["7-day forecast", "Experimental", "Open data"],
  });
}
