import { MapShell } from "@/components/map/MapShell";
import { SiteHeader } from "@/components/SiteHeader";

export default function Home() {
  return (
    <main className="flex h-dvh w-full flex-col overflow-hidden">
      <h1 className="sr-only">India weather and extreme-risk map</h1>
      <SiteHeader active="map" />
      <div className="relative min-h-0 flex-1">
        <MapShell />
      </div>
    </main>
  );
}
