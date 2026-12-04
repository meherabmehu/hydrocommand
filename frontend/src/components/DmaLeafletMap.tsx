"use client";

import React, { useEffect, useRef, useState } from "react";
import { Layers, WifiOff } from "lucide-react";

const RISK_COLORS: Record<string, string> = {
  urgent: "#dc2626",
  high: "#dc2626",
  medium: "#d97706",
  low: "#059669",
};

export function DmaLeafletMap({
  dmas,
  criticalSites,
  selectedDmaId,
  onSelectDma,
  showSites,
}: {
  dmas: any[];
  criticalSites: any[];
  selectedDmaId: string | null;
  onSelectDma: (dmaId: string) => void;
  showSites: boolean;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<any>(null);
  const layerGroupRef = useRef<any>(null);
  const [offlineMode, setOfflineMode] = useState(false);
  const [tileErrors, setTileErrors] = useState(0);
  const [mapReady, setMapReady] = useState(false);

  const extractPolygonCoords = (geojson: any): number[][][] | null => {
    if (!geojson) return null;
    const geom = geojson.type === "Feature" ? geojson.geometry : geojson;
    if (geom?.type === "Polygon" && Array.isArray(geom.coordinates)) {
      return geom.coordinates;
    }
    return null;
  };

  useEffect(() => {
    if (offlineMode || !containerRef.current || mapRef.current) return;
    let cancelled = false;

    import("leaflet").then((L) => {
      if (cancelled || !containerRef.current || mapRef.current) return;
      const map = L.map(containerRef.current, {
        center: [23.775, 90.388],
        zoom: 12,
        zoomControl: true,
      });

      const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
      });

      let errCount = 0;
      tiles.on("tileerror", () => {
        errCount += 1;
        setTileErrors(errCount);
        if (errCount >= 4) setOfflineMode(true);
      });

      tiles.addTo(map);
      layerGroupRef.current = L.layerGroup().addTo(map);
      mapRef.current = map;
      setMapReady(true);
    });

    return () => {
      cancelled = true;
      setMapReady(false);
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        layerGroupRef.current = null;
      }
    };
  }, [offlineMode]);

  useEffect(() => {
    if (offlineMode || !mapReady || !mapRef.current || !layerGroupRef.current) return;
    import("leaflet").then((L) => {
      const group = layerGroupRef.current;
      if (!group) return;
      group.clearLayers();

      dmas.forEach((d) => {
        const color = RISK_COLORS[d.risk_level] || "#0284c7";
        const isSelected = d.dma_id === selectedDmaId;
        const polyRings = extractPolygonCoords(d.boundary_geojson);
        const hasPoly = d.boundary_source === "official_geojson" && Boolean(polyRings);
        const feedStatus = d.data_freshness?.feed_status || "live";

        if (hasPoly && polyRings) {
          const coords = polyRings[0].map((c: number[]) => [c[1], c[0]] as [number, number]);
          const poly = L.polygon(coords, {
            color,
            weight: isSelected ? 4 : 2.5,
            fillColor: color,
            fillOpacity: isSelected ? 0.34 : 0.2,
            dashArray: d.degraded_mode ? "6 4" : undefined,
          });
          poly.bindTooltip(
            `<strong>${d.dma_id}</strong> (${d.name})<br/>Priority: ${d.operational_priority} (${d.risk_level})<br/>Sensor: ${feedStatus}<br/><em>Official Polygon</em>`,
            { sticky: true }
          );
          poly.on("click", () => onSelectDma(d.dma_id));
          poly.addTo(group);
        }

        if (typeof d.centroid_lat === "number" && typeof d.centroid_lon === "number") {
          const marker = L.circleMarker([d.centroid_lat, d.centroid_lon], {
            radius: isSelected ? 11 : 8,
            color: isSelected ? "#0f172a" : "#ffffff",
            weight: isSelected ? 3 : 2,
            fillColor: color,
            fillOpacity: 0.92,
          });
          marker.bindTooltip(
            `<strong>${d.dma_id}</strong> — ${d.name}<br/>Priority: ${d.operational_priority} | Conf: ${Math.round(
              (d.confidence || 0) * 100
            )}%<br/>Cause: ${d.issue_label}<br/>Geometry: ${
              hasPoly ? "Official Polygon" : "Centroid Marker (No Official Polygon)"
            }`
          );
          marker.on("click", () => onSelectDma(d.dma_id));
          marker.addTo(group);
        }
      });

      if (showSites) {
        criticalSites.forEach((s) => {
          if (typeof s.lat !== "number" || typeof s.lon !== "number") return;
          const pin = L.circleMarker([s.lat, s.lon], {
            radius: 5,
            color: "#0f172a",
            weight: 1.5,
            fillColor: "#0ea5e9",
            fillOpacity: 0.9,
          });
          pin.bindTooltip(`<strong>${s.name}</strong> (${s.site_type})<br/>DMA: ${s.dma_id}`);
          pin.addTo(group);
        });
      }
    });
  }, [dmas, criticalSites, selectedDmaId, showSites, offlineMode, mapReady, onSelectDma]);

  const renderOfflineSvg = () => {
    const minLat = 23.69;
    const maxLat = 23.89;
    const minLon = 90.33;
    const maxLon = 90.47;
    const toX = (lon: number) => ((lon - minLon) / (maxLon - minLon)) * 760 + 20;
    const toY = (lat: number) => (1 - (lat - minLat) / (maxLat - minLat)) * 420 + 20;

    return (
      <div className="relative h-[460px] w-full overflow-hidden rounded-b-lg bg-slate-100">
        <div className="absolute left-3 top-3 z-10 inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-900">
          <WifiOff className="h-3.5 w-3.5" /> Offline Coordinate Schematic (OSM tiles unavailable or toggled)
        </div>
        <svg viewBox="0 0 800 460" className="h-full w-full">
          {[100, 200, 300, 400, 500, 600, 700].map((x) => (
            <line key={x} x1={x} y1={0} x2={x} y2={460} stroke="#e2e8f0" strokeWidth={1} />
          ))}
          {[80, 160, 240, 320, 400].map((y) => (
            <line key={y} x1={0} y1={y} x2={800} y2={y} stroke="#e2e8f0" strokeWidth={1} />
          ))}

          {dmas.map((d) => {
            const polyRings = extractPolygonCoords(d.boundary_geojson);
            if (d.boundary_source !== "official_geojson" || !polyRings) return null;
            const pts = polyRings[0]
              .map((c: number[]) => `${toX(c[0]).toFixed(1)},${toY(c[1]).toFixed(1)}`)
              .join(" ");
            const color = RISK_COLORS[d.risk_level] || "#0284c7";
            const isSelected = d.dma_id === selectedDmaId;
            return (
              <polygon
                key={`poly-${d.dma_id}`}
                points={pts}
                fill={color}
                fillOpacity={isSelected ? 0.3 : 0.16}
                stroke={color}
                strokeWidth={isSelected ? 3 : 1.5}
                className="cursor-pointer"
                onClick={() => onSelectDma(d.dma_id)}
              />
            );
          })}

          {showSites &&
            criticalSites.map((s) =>
              typeof s.lat === "number" && typeof s.lon === "number" ? (
                <circle key={s.site_id} cx={toX(s.lon)} cy={toY(s.lat)} r={4.5} fill="#0ea5e9" stroke="#0f172a" strokeWidth={1} />
              ) : null
            )}

          {dmas.map((d) => {
            if (typeof d.centroid_lat !== "number" || typeof d.centroid_lon !== "number") return null;
            const cx = toX(d.centroid_lon);
            const cy = toY(d.centroid_lat);
            const color = RISK_COLORS[d.risk_level] || "#0284c7";
            const isSelected = d.dma_id === selectedDmaId;
            return (
              <g key={d.dma_id} className="cursor-pointer" onClick={() => onSelectDma(d.dma_id)}>
                <circle
                  cx={cx}
                  cy={cy}
                  r={isSelected ? 11 : 8}
                  fill={color}
                  stroke={isSelected ? "#0f172a" : "#ffffff"}
                  strokeWidth={isSelected ? 3 : 2}
                />
                <text x={cx + 12} y={cy + 4} fontSize="11" fontWeight={isSelected ? "700" : "600"} fill="#0f172a">
                  {d.dma_id} ({d.operational_priority})
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    );
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-red-600" /> High Risk
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Medium Risk
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" /> Low Risk
          </span>
          <span className="text-slate-400">|</span>
          <span className="text-slate-500">Polygons: Official GeoJSON (GUL-014, MDP-007) · Markers: Centroids</span>
        </div>
        <button
          type="button"
          onClick={() => setOfflineMode((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
        >
          <Layers className="h-3.5 w-3.5" />
          {offlineMode ? "Switch to OSM Map" : "Offline Schematic View"}
        </button>
      </div>

      {offlineMode ? renderOfflineSvg() : <div ref={containerRef} className="h-[460px] w-full" />}
      {tileErrors > 0 && !offlineMode && (
        <div className="border-t border-slate-200 bg-slate-50 px-4 py-1.5 text-[11px] text-slate-500">
          Some OpenStreetMap tiles failed to load; use &ldquo;Offline Schematic View&rdquo; at any time.
        </div>
      )}
    </div>
  );
}
