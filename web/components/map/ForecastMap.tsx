"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { useQuery } from "@tanstack/react-query";
import { BitmapLayer, GeoJsonLayer, PolygonLayer } from "deck.gl";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Map as MapView, Marker, NavigationControl, useControl, type MapRef } from "react-map-gl/maplibre";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import { buildRaster } from "@/lib/raster";
import { LEVEL_LABEL, riskOfProduct } from "@/lib/risk";
import { CellsSchema } from "@/lib/schema";
import { useMapStore } from "@/lib/store";
import { useTheme } from "@/components/theme";
import { useGrid } from "@/lib/use-grid";
import { useIsMobile } from "@/lib/use-mobile";
import { VARIABLE_META } from "@/lib/variables";
import { Controls } from "./Controls";
import { Legend } from "./Legend";
import { LocateButton } from "./LocateButton";
import { PointPanel } from "./PointPanel";

// The bundler relocates maplibre's worker; serve our own copy (scripts/copy-maplibre-worker.mjs).
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

// No third-party basemap on purpose: default web basemaps draw India's boundary differently from India's official
// depiction (blueprint §5.3). We draw the outline and state lines ourselves from DataMeet's community data
// (public/data/india-boundaries.json, made by `meghdristi data web-boundaries`).
const BLANK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [], // the sea colour comes from the wrapper, so it can follow light / dark mode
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
  const { variable, point, set } = useMapStore();
  const dark = useTheme() === "dark";
  const isMobile = useIsMobile();
  const mapRef = useRef<MapRef>(null);
  const [mapReady, setMapReady] = useState(false);
  const [hover, setHover] = useState<Hover | null>(null);
  // Next keeps this page, hidden, when another is opened. Hiding destroys the MapLibre map, but react-map-gl would
  // attach the layers and controls to that dead one on return (a blank map). So a hidden page gets a new map, which
  // starts where the old one was.
  const [mapKey, setMapKey] = useState(0);
  const [view, setView] = useState<{ longitude: number; latitude: number; zoom: number } | null>(null);
  useLayoutEffect(
    () => () => {
      setMapKey((k) => k + 1);
      setMapReady(false);
      setHover(null);
    },
    [],
  );
  const meta = VARIABLE_META[variable];

  const cellsQ = useQuery({
    queryKey: ["cells"],
    queryFn: async () => CellsSchema.parse(await (await fetch("/api/cells")).json()),
  });
  const gridQ = useGrid();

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
    // On a phone the forecast sheet covers the lower part of the screen: keep the place above it.
    map.flyTo({
      center: [point.lon, point.lat],
      zoom: Math.max(map.getZoom(), 6.5),
      duration: 1200,
      padding: isMobile ? { top: 110, bottom: 330, left: 0, right: 0 } : { top: 0, bottom: 0, left: 0, right: 0 },
    });
    set({ point: { ...point, fly: false } });
  }, [mapReady, point, set, isMobile]);

  // The smooth picture of the forecast: rebuilt only when the grid or the outline changes.
  const raster = useMemo(
    () => (cells && grid ? buildRaster(cells, grid, VARIABLE_META[grid.variable], boundaries) : null),
    [cells, grid, boundaries],
  );

  // Layer objects belong to one deck: waiting for the map to load also means a new map gets new ones.
  const layers = useMemo(() => {
    if (!mapReady || !cells || !grid) return [];
    const outline = boundaries?.features.filter((f) => f.properties?.kind === "outline");
    const isOutline = (f: GeoJSON.Feature) => f.properties?.kind === "outline";
    return [
      // Land under the data, so cells without a value (for example mountains for temperature) still read as land.
      ...(outline?.length
        ? [
            new GeoJsonLayer({
              id: "land",
              data: { type: "FeatureCollection", features: outline } as GeoJSON.FeatureCollection,
              filled: true,
              stroked: false,
              pickable: false,
              getFillColor: dark ? [48, 54, 62, 255] : [203, 207, 211, 255],
            }),
          ]
        : []),
      ...(raster
        ? [
            new BitmapLayer({
              id: "forecast",
              image: raster.canvas,
              bounds: raster.bounds,
              pickable: false,
              opacity: 0.97,
            }),
          ]
        : []),
      ...(boundaries
        ? [
            // State lines, then the crisp outline.
            new GeoJsonLayer({
              id: "boundaries",
              data: boundaries,
              filled: false,
              stroked: true,
              pickable: false,
              lineWidthUnits: "pixels",
              jointRounded: true,
              capRounded: true,
              getLineWidth: (f: GeoJSON.Feature) => (isOutline(f) ? 1.3 : 0.6),
              getLineColor: (f: GeoJSON.Feature) => (isOutline(f) ? (dark ? [226, 232, 240, 230] : [40, 44, 52, 235]) : dark ? [255, 255, 255, 70] : [40, 44, 52, 70]),
            }),
          ]
        : []),
      // Invisible cells on top: they only catch the pointer (value tooltip and the highlighted cell).
      new PolygonLayer<number>({
        id: "cells",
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
        getFillColor: (i) => (grid.values[i] === grid.missing ? [0, 0, 0, 0] : [0, 0, 0, 1]),
        updateTriggers: { getFillColor: [grid] },
        stroked: false,
        pickable: true,
        autoHighlight: true,
        highlightColor: [255, 255, 255, 80],
        onHover: (info) => setHover(info.index >= 0 ? { x: info.x, y: info.y, index: info.index } : null),
      }),
    ];
  }, [mapReady, cells, grid, indices, half, boundaries, raster, dark]);

  const hoverRaw = hover && grid ? grid.values[hover.index] : undefined;
  const hoverValue = hover && grid && hoverRaw !== undefined && hoverRaw !== grid.missing ? hoverRaw * grid.scale + grid.offset : null;

  const hoverRisk = grid ? riskOfProduct(grid.product) : null;

  return (
    <div className="relative h-dvh w-full bg-sea">
      <MapView
        key={mapKey}
        ref={mapRef}
        onLoad={() => setMapReady(true)}
        onMoveEnd={(e) => {
          const { longitude, latitude, zoom } = e.viewState;
          setView({ longitude, latitude, zoom });
        }}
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
        initialViewState={view ?? { longitude: 82.5, latitude: 22.5, zoom: window.innerWidth < 640 ? 3 : 3.9 }}
        minZoom={3}
        maxZoom={9}
        mapStyle={BLANK_STYLE}
        style={{ width: "100%", height: "100%" }}
        attributionControl={false}
      >
        {!isMobile && <NavigationControl position="top-right" showCompass={false} />}
        <DeckOverlay interleaved={false} layers={layers} />
        {point && (
          <Marker longitude={point.lon} latitude={point.lat} anchor="center" style={{ zIndex: 10 }}>
            <div className="relative h-4 w-4">
              <span className="absolute inset-0 animate-ping rounded-full bg-accent/50" />
              <span className="absolute inset-0 rounded-full border-2 border-white bg-accent shadow-md shadow-black/40" />
            </div>
          </Marker>
        )}
      </MapView>

      <Controls loading={gridQ.isFetching}>
        <Legend meta={meta} />
      </Controls>
      <PointPanel />
      <LocateButton className="absolute right-[10px] top-[7.75rem] z-10 max-sm:hidden" />

      {hover && hoverValue !== null && cells && (
        <div
          className="pointer-events-none absolute z-20 rounded-lg bg-ink px-3 py-2 text-xs text-paper shadow-lg shadow-black/25"
          style={{ left: hover.x + 14, top: hover.y + 14 }}
        >
          <div className="text-base font-semibold tabular-nums">
            {hoverRisk ? (
              `${hoverRisk.label}: ${LEVEL_LABEL[Math.round(hoverValue)].toLowerCase()}`
            ) : (
              <>
                {hoverValue.toFixed(1)} <span className="text-xs font-normal text-paper/60">{meta.unit}</span>
              </>
            )}
          </div>
          <div className="text-paper/60">
            {cells.lat[hover.index].toFixed(2)}°N, {cells.lon[hover.index].toFixed(2)}°E
          </div>
          <div className="mt-1 text-[11px] text-paper/50">Click for the forecast of this place</div>
        </div>
      )}

      {(cellsQ.isError || gridQ.isError) && (
        <div role="alert" className="absolute left-1/2 top-16 z-30 -translate-x-1/2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-800 shadow-md ring-1 ring-red-200">
          Could not load forecast data. Please try again.
        </div>
      )}
    </div>
  );
}
