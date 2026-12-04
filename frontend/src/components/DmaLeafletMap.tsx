"use client";

import React, { useEffect, useRef, useState } from "react";
import { Layers, WifiOff } from "lucide-react";

interface MapDma {
  dma_id: string;
  name: string;
  zone: string;
  has_official_polygon: boolean;
  geometry_provenance: string;
  geometry: any;
  centroid: { lat: number; lon: number };
  priority_score: number;
  priority_level: string;
  leak_likelihood: number;
  confidence: number;
  likely_cause: string;
  cause_label: string;
  sensor_status: string;
  conflict_detected: boolean;
  degraded_mode: boolean;
  recommended_action: string;
}

const PRIORITY_COLORS: Record<string, string> = {
  urgent: "#dc2626",
  high: "#d97706",
  medium: "#0284c7",
  low: "#059669",
};

export function DmaLeafletMap({
  dmas,
  reports,
  selectedDmaId,
  onSelectDma,
  showReports,
}: {
  dmas: MapDma[];
  reports: any[];
  selectedDmaId: string | null;
  onSelectDma: (dmaId: string) => void;
  showReports: boolean;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<any>(null);
  const layerGroupRef = useRef<any>(null);
  const [offlineMode, setOfflineMode] = useState(false);
  const [tileErrors, setTileErrors] = useState(0);

  // Initialize Leaflet map
  useEffect(() => {
    if (offlineMode || !containerRef.current || mapRef.current) return;
    let cancelled = false;

    import("leaflet").then((L) => {
      if (cancelled || !containerRef.current || mapRef.current) return;
      const map = L.map(containerRef.current, {
        center: [23.78, 90.39],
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
        if (errCount >= 4) {
          setOfflineMode(true);
        }
      });

      tiles.addTo(map);
      layerGroupRef.current = L.layerGroup().addTo(map);
      mapRef.current = map;
    });

    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        layerGroupRef.current = null;
      }
    };
  }, [offlineMode]);

  // Render DMA polygons, centroid markers, and report pins
  useEffect(() => {
    if (offlineMode || !mapRef.current || !layerGroupRef.current) return;
    import("leaflet").then((L) => {
      const group = layerGroupRef.current;
      if (!group) return;
      group.clearLayers();

      dmas.forEach((d) => {
        const color = PRIORITY_COLORS[d.priority_level] || "#0284c7";
        const isSelected = d.dma_id === selectedDmaId;

        if (d.has_official_polygon && d.geometry?.type === "Polygon") {
          const coords = d.geometry.coordinates[0].map((c: number[]) => [c[1], c[0]] as [number, number]);
          const poly = L.polygon(coords, {
            color,
            weight: isSelected ? 4 : 2,
            fillColor: color,
            fillOpacity: isSelected ? 0.32 : 0.18,
            dashArray: d.degraded_mode ? "6 4" : undefined,
          });
          poly.bindTooltip(
            `<strong>${d.dma_id}</strong> (${d.name})<br/>Priority: ${d.priority_score} (${d.priority_level})<br/>Sensor: ${d.sensor_status}<br/><em>Official Polygon</em>`,
            { sticky: true }
          );
          poly.on("click", () => onSelectDma(d.dma_id));
          poly.addTo(group);
        }

        // Centroid circle marker for every DMA
        const radius = isSelected ? 11 : 8;
        const marker = L.circleMarker([d.centroid.lat, d.centroid.lon], {
          radius,
          color: isSelected ? "#0f172a" : "#ffffff",
          weight: isSelected ? 3 : 2,
          fillColor: color,
          fillOpacity: 0.92,
        });
        marker.bindTooltip(
          `<strong>${d.dma_id}</strong> — ${d.name}<br/>Priority: ${d.priority_score} | Conf: ${Math.round(
            d.confidence * 100
          )}%<br/>Cause: ${d.cause_label}<br/>Geometry: ${
            d.has_official_polygon ? "Official Polygon" : "Centroid Marker (No Official Polygon)"
          }`
        );
        marker.on("click", () => onSelectDma(d.dma_id));
        marker.addTo(group);
      });

      if (showReports) {
        reports.forEach((r) => {
          if (typeof r.lat !== "number" || typeof r.lon !== "number") return;
          const pin = L.circleMarker([r.lat, r.lon], {
            radius: 4.5,
            color: "#0f172a",
            weight: 1,
            fillColor: "#0ea5e9",
            fillOpacity: 0.85,
          });
          pin.bindTooltip(
            `<strong>Report ${r.report_id}</strong> (${r.dma_id})<br/>${r.category} · ${r.location_desc || ""}`
          );
          pin.addTo(group);
        });
      }
    });
  }, [dmas, reports, selectedDmaId, showReports, offlineMode, onSelectDma]);

  // Offline / Schematic Fallback SVG (coordinate-accurate Dhaka projection)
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
          {/* Subtle lat/lon reference grid */}
          {[100, 200, 300, 400, 500, 600, 700].map((x) => (
            <line key={x} x1={x} y1={0} x2={x} y2={460} stroke="#e2e8f0" strokeWidth={1} />
          ))}
          {[80, 160, 240, 320, 400].map((y) => (
            <line key={y} x1={0} y1={y} x2={800} y2={y} stroke="#e2e8f0" strokeWidth={1} />
          ))}

          {/* Official Polygons */}
          {dmas.map((d) => {
            if (!d.has_official_polygon || d.geometry?.type !== "Polygon") return null;
            const pts = d.geometry.coordinates[0]
              .map((c: number[]) => `${toX(c[0]).toFixed(1)},${toY(c[1]).toFixed(1)}`)
              .join(" ");
            const color = PRIORITY_COLORS[d.priority_level] || "#0284c7";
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

          {/* Report Pins */}
          {showReports &&
            reports.map((r) =>
              typeof r.lat === "number" && typeof r.lon === "number" ? (
                <circle
                  key={r.report_id}
                  cx={toX(r.lon)}
                  cy={toY(r.lat)}
                  r={4}
                  fill="#0ea5e9"
                  stroke="#0f172a"
                  strokeWidth={0.8}
                />
              ) : null
            )}

          {/* DMA Centroid Markers */}
          {dmas.map((d) => {
            const cx = toX(d.centroid.lon);
            const cy = toY(d.centroid.lat);
            const color = PRIORITY_COLORS[d.priority_level] || "#0284c7";
            const isSelected = d.dma_id === selectedDmaId;
            return (
              <g
                key={d.dma_id}
                className="cursor-pointer"
                onClick={() => onSelectDma(d.dma_id)}
              >
                <circle
                  cx={cx}
                  cy={cy}
                  r={isSelected ? 11 : 8}
                  fill={color}
                  stroke={isSelected ? "#0f172a" : "#ffffff"}
                  strokeWidth={isSelected ? 3 : 2}
                />
                <text
                  x={cx + 12}
                  y={cy + 4}
                  fontSize="11"
                  fontWeight={isSelected ? "700" : "600"}
                  fill="#0f172a"
                >
                  {d.dma_id} ({d.priority_score})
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
            <span className="h-2.5 w-2.5 rounded-full bg-red-600" /> Urgent
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> High
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-600" /> Medium
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" /> Low
          </span>
          <span className="text-slate-400">|</span>
          <span className="text-slate-500">
            Polygons: Official GeoJSON (GUL-014, MDP-007) · Markers: Centroids
          </span>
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

      {offlineMode ? (
        renderOfflineSvg()
      ) : (
        <div ref={containerRef} className="h-[460px] w-full" />
      )}
      {tileErrors > 0 && !offlineMode && (
        <div className="border-t border-slate-200 bg-slate-50 px-4 py-1.5 text-[11px] text-slate-500">
          Some OpenStreetMap tiles are slow to load; use &ldquo;Offline Schematic View&rdquo; at any time.
        </div>
      )}
    </div>
  );
}
