"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { useQuery } from "@tanstack/react-query";
import { GeoJsonLayer, PolygonLayer } from "deck.gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { Map as MapView, Marker, useControl, type MapRef } from "react-map-gl/maplibre";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import { colorFor } from "@/lib/colors";
import { CellsSchema, GridSchema } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { useEffectiveProduct } from "@/lib/use-latest";
import { VARIABLE_META } from "@/lib/variables";
import { Controls } from "./Controls";
import { Legend } from "./Legend";
import { PointPanel } from "./PointPanel";

// The bundler relocates maplibre's worker; serve our own copy (scripts/copy-maplibre-worker.mjs).
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

// No third-party basemap on purpose: default web basemaps draw India's boundary differently from India's official
// depiction (blueprint §5.3). We draw the outline and state lines ourselves from DataMeet's community data
// (public/data/india-boundaries.json, made by `meghdristi data web-boundaries`).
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
  const { variable, lead, point, set } = useMapStore();
  const { product } = useEffectiveProduct();
  const mapRef = useRef<MapRef>(null);
  const [mapReady, setMapReady] = useState(false);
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

  const boundariesQ = useQuery({
    queryKey: ["boundaries"],
    queryFn: async () => {
      const r = await fetch("/data/india-boundaries.json");
      if (!r.ok) throw new Error(`boundaries ${r.status}`);
      return (await r.json()) as GeoJSON.FeatureCollection;
    },
    staleTime: Infinity,
  });
  const boundaries = boundariesQ.data;

  const cells = cellsQ.data;
  const grid = gridQ.data;
  const half = cells ? cells.resolution / 2 : 0;
  const indices = useMemo(() => (cells ? Array.from({ length: cells.count }, (_, i) => i) : []), [cells]);

  // A place picked from search (or a shared link) moves the map there once; a click on the map does not.
  useEffect(() => {
    if (!mapReady || !point?.fly || !mapRef.current) return;
    const map = mapRef.current;
    map.flyTo({ center: [point.lon, point.lat], zoom: Math.max(map.getZoom(), 6.5), duration: 1200 });
    set({ point: { ...point, fly: false } });
  }, [mapReady, point, set]);

  const layers = useMemo(() => {
    if (!cells || !grid) return [];
    const m = VARIABLE_META[grid.variable];
    const lines = boundaries
      ? [
          new GeoJsonLayer({
            id: "boundaries",
            data: boundaries,
            filled: false,
            stroked: true,
            pickable: false,
            lineWidthUnits: "pixels",
            getLineWidth: (f: GeoJSON.Feature) => (f.properties?.kind === "outline" ? 1.6 : 0.6),
            getLineColor: (f: GeoJSON.Feature) => (f.properties?.kind === "outline" ? [240, 244, 250, 235] : [240, 244, 250, 90]),
          }),
        ]
      : [];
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
      ...lines,
    ];
  }, [cells, grid, indices, half, boundaries]);

  const hoverRaw = hover && grid ? grid.values[hover.index] : undefined;
  const hoverValue = hover && grid && hoverRaw !== undefined && hoverRaw !== grid.missing ? hoverRaw * grid.scale + grid.offset : null;

  return (
    <div className="relative h-dvh w-full">
      <MapView
        ref={mapRef}
        onLoad={() => setMapReady(true)}
        onClick={(e) =>
          set({
            point: {
              lat: Math.round(e.lngLat.lat * 1000) / 1000,
              lon: Math.round(e.lngLat.lng * 1000) / 1000,
              name: null,
              fly: false,
            },
          })
        }
        initialViewState={{ longitude: 82.5, latitude: 22.5, zoom: 3.9 }}
        minZoom={3}
        maxZoom={9}
        mapStyle={BLANK_STYLE}
        style={{ width: "100%", height: "100%" }}
        attributionControl={false}
      >
        <DeckOverlay interleaved={false} layers={layers} />
        {point && (
          <Marker longitude={point.lon} latitude={point.lat} anchor="center">
            <div className="h-4 w-4 rounded-full border-2 border-white bg-black/50 shadow ring-2 ring-black/50" />
          </Marker>
        )}
      </MapView>

      <Controls loading={gridQ.isFetching} />
      <Legend meta={meta} />
      <PointPanel />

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
