import { OG_SIZE, ogImage } from "@/lib/og";

export const alt = "MeghDristi climate explorer: how rainfall, temperature and humid heat have changed across India";
export const size = OG_SIZE;
export const contentType = "image/png";

export default function Image() {
  return ogImage({
    kicker: "Climate",
    title: "How India's rain and heat have changed",
    subtitle: "The long-term trend in rainfall, temperature and humid heat for every part of the country.",
    chips: ["Rainfall", "Temperature", "Humid heat"],
  });
}
