"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ExternalLink, Filter } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge, SensorBadge } from "@/components/Badges";
import { DmaLeafletMap } from "@/components/DmaLeafletMap";
import { apiFetch } from "@/lib/api";

function confLevel(c: number) {
  if (c >= 0.72) return "high";
  if (c >= 0.45) return "medium";
  return "low";
}

export default function CoordinatorMapPage() {
  const [mapData, setMapData] = useState<any>(null);
  const [selectedDmaId, setSelectedDmaId] = useState<string | null>(null);
  const [filterMode, setFilterMode] = useState<"all" | "high" | "conflict" | "degraded">("all");
  const [showSites, setShowSites] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/api/v1/map")
      .then((m) => {
        setMapData(m);
        const sorted = [...(m.dmas || [])].sort((a: any, b: any) => (a.rank || 99) - (b.rank || 99));
        if (sorted[0]?.dma_id) setSelectedDmaId(sorted[0].dma_id);
      })
      .catch((err) => setError(err?.detail || "Could not load DMA map"));
  }, []);

  const filteredDmas = useMemo(() => {
    const list = mapData?.dmas || [];
    if (filterMode === "high") return list.filter((d: any) => ["urgent", "high"].includes(d.risk_level));
    if (filterMode === "conflict") return list.filter((d: any) => d.conflict_detected);
    if (filterMode === "degraded")
      return list.filter((d: any) => d.degraded_mode || d.data_freshness?.feed_status !== "live");
    return list;
  }, [mapData, filterMode]);

  const selected = (mapData?.dmas || []).find((d: any) => d.dma_id === selectedDmaId);

  return (
    <AppShell
      title="Interactive DMA Map"
      subtitle="Official polygons (Gulshan-2, Mirpur-10) + centroid markers for remaining DMAs + critical sites"
      allowedRoles={["coordinator", "nrw_analyst", "admin"]}
    >
      <div className="space-y-4">
        {error && <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>}

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1 font-semibold text-slate-600">
              <Filter className="h-3.5 w-3.5" /> Filter DMAs:
            </span>
            {(
              [
                ["all", "All 8 DMAs"],
                ["high", "High Priority"],
                ["conflict", "Evidence Conflicts"],
                ["degraded", "Delayed / Offline"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setFilterMode(k)}
                className={`rounded-md px-2.5 py-1 font-medium ${
                  filterMode === k
                    ? "bg-sky-700 text-white"
                    : "border border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={showSites}
              onChange={(e) => setShowSites(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show Critical Sites ({mapData?.critical_sites?.length || 0})
          </label>
        </div>

        <div className="grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-8 space-y-4">
            <DmaLeafletMap
              dmas={filteredDmas}
              criticalSites={mapData?.critical_sites || []}
              selectedDmaId={selectedDmaId}
              onSelectDma={setSelectedDmaId}
              showSites={showSites}
            />

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {(mapData?.dmas || []).map((d: any) => (
                <button
                  key={d.dma_id}
                  onClick={() => setSelectedDmaId(d.dma_id)}
                  className={`rounded-md border p-2.5 text-left text-xs transition-colors ${
                    d.dma_id === selectedDmaId ? "border-sky-600 bg-sky-50" : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="font-bold text-slate-900">{d.dma_id}</div>
                  <div className="truncate text-slate-500">{d.name}</div>
                  <div className="mt-1 flex items-center justify-between">
                    <span className="font-semibold text-slate-800">{d.operational_priority}</span>
                    <span className="text-[11px] capitalize text-slate-500">
                      {d.data_freshness?.feed_status || "live"}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-4 rounded-lg border border-slate-200 bg-white p-5">
            {selected ? (
              <div className="space-y-4">
                <div>
                  <div className="text-xs font-medium text-slate-500">
                    Rank #{selected.rank} · Zone {selected.zone_code}
                  </div>
                  <h2 className="text-base font-bold text-slate-900">
                    {selected.dma_id} — {selected.name}
                  </h2>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <PriorityBadge level={selected.risk_level} score={selected.operational_priority} />
                    <ConfidenceBadge level={confLevel(selected.confidence)} value={selected.confidence} />
                    <SensorBadge status={selected.data_freshness?.feed_status || "live"} />
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  <strong>Map Geometry:</strong>{" "}
                  {selected.boundary_source === "official_geojson"
                    ? "Official Data_Pack GeoJSON polygon"
                    : "Centroid marker only (official polygon not in Data_Pack)"}
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-slate-500">Reports (Indep / Raw)</div>
                    <div className="mt-0.5 text-base font-bold text-slate-900">
                      {selected.independent_reports_count} / {selected.raw_reports_count}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 p-2.5">
                    <div className="text-slate-500">Likely Cause</div>
                    <div className="mt-0.5 text-xs font-bold text-sky-800">{selected.issue_label}</div>
                  </div>
                </div>

                {selected.conflict_detected && (
                  <div className="flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>Conflicting sensor vs citizen report signals — verify before dispatch.</span>
                  </div>
                )}

                {selected.recommended_next_step && (
                  <div>
                    <div className="text-xs font-bold text-slate-800">Recommended Action</div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-700">{selected.recommended_next_step}</p>
                  </div>
                )}

                {selected.supporting_evidence?.length > 0 && (
                  <div>
                    <div className="text-xs font-bold text-slate-800">Supporting Evidence</div>
                    <ul className="mt-1.5 space-y-1.5 text-xs text-slate-600">
                      {selected.supporting_evidence.map((ev: any, idx: number) => (
                        <li key={idx} className="rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5">
                          {typeof ev === "string" ? ev : `${ev.factor || ev.signal || "Signal"}: ${ev.detail || ev.value || ""}`}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {selected.bangla_alert && (
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="font-semibold text-slate-800">Bangla Alert (বাংলা)</div>
                    <p className="mt-1 text-slate-700 leading-relaxed">{selected.bangla_alert}</p>
                  </div>
                )}

                <Link
                  href={`/coordinator/queue?dma=${selected.dma_id}`}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-md bg-sky-700 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-800"
                >
                  Open in Priority Queue <ExternalLink className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <div className="text-sm text-slate-500">Select a DMA on the map to inspect evidence.</div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
