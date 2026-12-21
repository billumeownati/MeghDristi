import { OG_SIZE, ogImage } from "@/lib/og";

export const alt = "MeghDristi research: how much machine learning improves ECMWF forecasts over India, and 75 years of rainfall trends";
export const size = OG_SIZE;
export const contentType = "image/png";

export default function Image() {
  return ogImage({
    kicker: "Research",
    title: "What the model learned, and what India's rain is doing",
    subtitle: "Forecast skill at places it has never seen, honest uncertainty, and 1951-2025 trends in extreme rain.",
    chips: ["Forecast skill", "Uncertainty", "Rainfall trends"],
  });
}
