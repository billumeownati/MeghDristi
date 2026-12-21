"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { useQuery } from "@tanstack/react-query";
import { PolygonLayer } from "deck.gl";
import { useMemo, useState } from "react";
import { Map as MapView, useControl } from "react-map-gl/maplibre";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import { colorFor } from "@/lib/colors";
import { CellsSchema, GridSchema } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { VARIABLE_META } from "@/lib/variables";
import { Controls } from "./Controls";
import { Legend } from "./Legend";

// The bundler relocates maplibre's worker; serve our own copy (scripts/copy-maplibre-worker.mjs).
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

// No third-party basemap on purpose: default web basemaps draw India's boundary differently from Survey of
// India data (blueprint §5.3). Until the SoI-based PMTiles basemap exists, the map shows only our grid cells.
const BLANK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "bg", type: "background", paint: { "background-color": "#0b1220" } }],
};

function DeckOverlay(props: ConstructorParameters<typeof MapboxOverlay>[0]) {
  const overlay = useControl<MapboxOverlay>(() => new MapboxOverlay(props));
  overlay.setProps(props);
  return null;
}

interface Hover {
  x: number;
  y: number;
  index: number;
}

export default function ForecastMap() {
  const { variable, lead, product } = useMapStore();
  const meta = VARIABLE_META[variable];
  const [hover, setHover] = useState<Hover | null>(null);

  const cellsQ = useQuery({
    queryKey: ["cells"],
    queryFn: async () => CellsSchema.parse(await (await fetch("/api/cells")).json()),
  });
  const gridQ = useQuery({
    queryKey: ["grid", variable, lead, product],
    queryFn: async () => {
      const res = await fetch(`/api/grid/${variable}/${lead}?product=${product}`);
      if (!res.ok) throw new Error(`grid request failed: ${res.status}`);
      return GridSchema.parse(await res.json());
    },
    placeholderData: (prev) => prev,
  });

  const cells = cellsQ.data;
  const grid = gridQ.data;
  const half = cells ? cells.resolution / 2 : 0;
  const indices = useMemo(() => (cells ? Array.from({ length: cells.count }, (_, i) => i) : []), [cells]);

  const layers = useMemo(() => {
    if (!cells || !grid) return [];
    const m = VARIABLE_META[grid.variable];
    return [
      new PolygonLayer<number>({
        id: "grid",
        data: indices,
        getPolygon: (i) => {
          const lat = cells.lat[i];
          const lon = cells.lon[i];
          return [
            [lon - half, lat - half],
            [lon + half, lat - half],
            [lon + half, lat + half],
            [lon - half, lat + half],
          ];
        },
        getFillColor: (i) =>
          grid.values[i] === grid.missing ? [0, 0, 0, 0] : colorFor(m, grid.values[i] * grid.scale + grid.offset),
        stroked: false,
        pickable: true,
        autoHighlight: true,
        highlightColor: [255, 255, 255, 90],
        updateTriggers: { getFillColor: [grid] },
        transitions: { getFillColor: 250 },
        onHover: (info) => setHover(info.index >= 0 ? { x: info.x, y: info.y, index: info.index } : null),
      }),
    ];
  }, [cells, grid, indices, half]);

  const hoverRaw = hover && grid ? grid.values[hover.index] : undefined;
  const hoverValue = hover && grid && hoverRaw !== undefined && hoverRaw !== grid.missing ? hoverRaw * grid.scale + grid.offset : null;

  return (
    <div className="relative h-dvh w-full">
      <MapView
        initialViewState={{ longitude: 82.5, latitude: 22.5, zoom: 3.9 }}
        minZoom={3}
        maxZoom={9}
        mapStyle={BLANK_STYLE}
        style={{ width: "100%", height: "100%" }}
        attributionControl={false}
      >
        <DeckOverlay interleaved={false} layers={layers} />
      </MapView>

      <Controls loading={gridQ.isFetching} />
      <Legend meta={meta} />

      {hover && hoverValue !== null && cells && (
        <div
          className="pointer-events-none absolute z-20 rounded-md bg-black/80 px-2.5 py-1.5 text-xs text-white shadow"
          style={{ left: hover.x + 12, top: hover.y + 12 }}
        >
          <div className="font-medium">
            {hoverValue.toFixed(1)} {meta.unit}
          </div>
          <div className="text-white/60">
            {cells.lat[hover.index].toFixed(2)}°N, {cells.lon[hover.index].toFixed(2)}°E
          </div>
        </div>
      )}

      {(cellsQ.isError || gridQ.isError) && (
        <div role="alert" className="absolute left-1/2 top-16 z-30 -translate-x-1/2 rounded bg-red-900 px-3 py-2 text-sm text-white">
          Could not load forecast data. Please try again.
        </div>
      )}
    </div>
  );
}
