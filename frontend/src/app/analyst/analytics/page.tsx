"use client";

import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Info } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

const DMAS = [
  "DMA-GUL-014",
  "DMA-MDP-007",
  "DMA-DHN-003",
  "DMA-JTR-002",
  "DMA-BRD-005",
  "DMA-UTT-011",
  "DMA-MOT-012",
  "DMA-MDP-019",
];

export default function AnalystAnalyticsPage() {
  const [dmaId, setDmaId] = useState("DMA-GUL-014");
  const [includeSynthetic, setIncludeSynthetic] = useState(true);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch(`/api/v1/analytics/timeseries?dma_id=${dmaId}&include_synthetic=${includeSynthetic}`)
      .then(setData)
      .finally(() => setLoading(false));
  }, [dmaId, includeSynthetic]);

  const series = (data?.series || []).map((p: any) => ({
    ...p,
    date: (p.timestamp || "").slice(0, 10),
    isOfficial: p.data_source !== "synthetic_baseline_90d",
  }));

  return (
    <AppShell
      title="Water Loss Analytics"
      subtitle="Distinguish physical night-flow leakage from commercial billing artifacts and demand shifts"
      allowedRoles={["nrw_analyst", "coordinator", "admin"]}
    >
      <div className="space-y-5">
        {/* Controls & Data Provenance Banner */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-xs font-semibold text-slate-700">Select DMA:</label>
            <select
              value={dmaId}
              onChange={(e) => setDmaId(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium"
            >
              {DMAS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={includeSynthetic}
              onChange={(e) => setIncludeSynthetic(e.target.checked)}
              className="rounded border-slate-300"
            />
            Include 90-Day Generated Synthetic Baseline History
          </label>
        </div>

        {/* Provenance Transparency */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-sky-200 bg-sky-50 px-4 py-2.5 text-xs text-sky-900">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0" />
            <span>
              <strong>Data Provenance:</strong> Showing{" "}
              <strong>{data?.official_points ?? 0}</strong> official Data_Pack point(s) and{" "}
              <strong>{data?.synthetic_points ?? 0}</strong> clearly labelled synthetic baseline point(s).
            </span>
          </div>
          {data?.dma && (
            <span className="font-medium">
              {data.dma.name} · {data.dma.zone} · Pop: {data.dma.population?.toLocaleString()}
            </span>
          )}
        </div>

        {/* Chart 1: Physical Night Flow vs Apparent Loss */}
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-3">
            <h2 className="text-sm font-bold text-slate-900">
              Minimum Night Flow (Physical Loss Signal) vs Apparent Loss % (Commercial/Billing Signal)
            </h2>
            <p className="text-xs text-slate-500">
              Physical leaks drive sustained Night Flow (m³/h) spikes; billing batch anomalies spike Apparent Loss % while Night Flow stays flat.
            </p>
          </div>

          {loading ? (
            <div className="h-72 flex items-center justify-center text-sm text-slate-500">Loading series...</div>
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={24} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11 }} label={{ value: "m³/h", angle: -90, position: "insideLeft", fontSize: 11 }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} label={{ value: "%", angle: 90, position: "insideRight", fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line yAxisId="left" type="monotone" dataKey="night_flow_m3h" name="Night Flow (m³/h)" stroke="#0369a1" strokeWidth={2} dot={false} />
                  <Line yAxisId="right" type="monotone" dataKey="apparent_loss_pct" name="Apparent Loss (%)" stroke="#d97706" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Chart 2: Pressure & Inflow */}
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-3">
            <h2 className="text-sm font-bold text-slate-900">
              Daily Inflow (m³/day) vs Average Pressure (bar)
            </h2>
            <p className="text-xs text-slate-500">
              Demand surges raise inflow across peak hours, whereas major main bursts combine elevated inflow with localized pressure drops.
            </p>
          </div>
          {!loading && (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={24} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                  <YAxis yAxisId="right" orientation="right" domain={[0, 4]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line yAxisId="left" type="monotone" dataKey="inflow_m3_day" name="Inflow (m³/day)" stroke="#0d9488" strokeWidth={2} dot={false} />
                  <Line yAxisId="right" type="monotone" dataKey="avg_pressure_bar" name="Pressure (bar)" stroke="#dc2626" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Recent Raw Rows with Explicit Source Tag */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
            Recent Telemetry Points ({dmaId}) — Official vs Synthetic Provenance
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2">Timestamp (UTC)</th>
                  <th className="px-3 py-2">Provenance</th>
                  <th className="px-3 py-2">Inflow (m³/d)</th>
                  <th className="px-3 py-2">Night Flow (m³/h)</th>
                  <th className="px-3 py-2">Apparent Loss %</th>
                  <th className="px-3 py-2">Pressure (bar)</th>
                  <th className="px-3 py-2">Temp (°C)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {series.slice(-10).reverse().map((p: any, idx: number) => (
                  <tr key={idx}>
                    <td className="px-3 py-2 font-mono">{p.timestamp}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                          p.isOfficial
                            ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                            : "bg-slate-100 text-slate-700 border border-slate-200"
                        }`}
                      >
                        {p.isOfficial ? "Official Data_Pack" : "Synthetic Baseline"}
                      </span>
                    </td>
                    <td className="px-3 py-2">{p.inflow_m3_day}</td>
                    <td className="px-3 py-2 font-semibold">{p.night_flow_m3h}</td>
                    <td className="px-3 py-2">{p.apparent_loss_pct}%</td>
                    <td className="px-3 py-2">{p.avg_pressure_bar}</td>
                    <td className="px-3 py-2">{p.temp_c ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
