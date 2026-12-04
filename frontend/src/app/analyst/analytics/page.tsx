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
import { apiFetch, getStoredToken } from "@/lib/api";

export default function AnalystAnalyticsPage() {
  const [dmaId, setDmaId] = useState("DMA-GUL-014");
  const [days, setDays] = useState(45);
  const [includeSynthetic, setIncludeSynthetic] = useState(true);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getStoredToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    apiFetch(`/api/v1/analytics/timeseries?dma_id=${dmaId}&days=${days}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [dmaId, days]);

  const rawSeries: any[] = data?.series || [];
  const series = includeSynthetic ? rawSeries : rawSeries.filter((p) => !p.is_synthetic);
  const officialCount = rawSeries.filter((p) => !p.is_synthetic).length;
  const syntheticCount = rawSeries.filter((p) => p.is_synthetic).length;

  return (
    <AppShell
      title="Water Loss Analytics"
      subtitle="Distinguish physical night-flow leakage from commercial billing artifacts and demand shifts"
      allowedRoles={["nrw_analyst", "coordinator", "admin"]}
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-xs font-semibold text-slate-700">Select DMA:</label>
            <select
              value={dmaId}
              onChange={(e) => setDmaId(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium"
            >
              {(data?.available_dmas || [{ dma_id: "DMA-GUL-014", name: "Gulshan-2" }]).map((d: any) => (
                <option key={d.dma_id} value={d.dma_id}>
                  {d.dma_id} — {d.name}
                </option>
              ))}
            </select>
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
            >
              <option value={14}>Last 14 days</option>
              <option value={45}>Last 45 days</option>
              <option value={95}>Full 90-day baseline</option>
            </select>
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={includeSynthetic}
              onChange={(e) => setIncludeSynthetic(e.target.checked)}
              className="rounded border-slate-300"
            />
            Include Generated 90-Day Synthetic Baseline History
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-sky-200 bg-sky-50 px-4 py-2.5 text-xs text-sky-900">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0" />
            <span>
              <strong>Data Provenance:</strong> Showing <strong>{officialCount}</strong> official Data_Pack point(s) and{" "}
              <strong>{includeSynthetic ? syntheticCount : 0}</strong> clearly labelled synthetic baseline extension point(s).
            </span>
          </div>
          {data?.summary && (
            <span className="font-medium">
              Avg Apparent Loss: {data.summary.avg_apparent_loss_pct}% · Billing Artifacts Flagged:{" "}
              {data.summary.possible_billing_artifacts}
            </span>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-3">
            <h2 className="text-sm font-bold text-slate-900">
              Minimum Night Flow (kL/h, Physical Loss) vs Apparent Loss % (Commercial/Billing)
            </h2>
            <p className="text-xs text-slate-500">
              Physical leaks drive sustained Night Flow spikes; billing batch anomalies spike Apparent Loss % while Night Flow stays flat.
            </p>
          </div>
          {loading ? (
            <div className="h-72 flex items-center justify-center text-sm text-slate-500">Loading series...</div>
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={20} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line isAnimationActive={false} yAxisId="left" type="monotone" dataKey="night_flow_kl_h" name="Night Flow (kL/h)" stroke="#0369a1" strokeWidth={2} dot={false} />
                  <Line isAnimationActive={false} yAxisId="right" type="monotone" dataKey="apparent_loss_pct" name="Apparent Loss (%)" stroke="#d97706" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-3">
            <h2 className="text-sm font-bold text-slate-900">Daily Inflow vs Metered Consumption (kL)</h2>
            <p className="text-xs text-slate-500">
              Comparing total DMA supply against billed metered consumption isolates demand surges from unbilled loss.
            </p>
          </div>
          {!loading && (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={20} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line isAnimationActive={false} type="monotone" dataKey="inflow_kl" name="Inflow (kL)" stroke="#0d9488" strokeWidth={2} dot={false} />
                  <Line isAnimationActive={false} type="monotone" dataKey="metered_consumption_kl" name="Metered Consumption (kL)" stroke="#64748b" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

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
                  <th className="px-3 py-2">Inflow (kL)</th>
                  <th className="px-3 py-2">Metered (kL)</th>
                  <th className="px-3 py-2">Night Flow (kL/h)</th>
                  <th className="px-3 py-2">Apparent Loss %</th>
                  <th className="px-3 py-2">Flags</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {series.slice(-10).reverse().map((p: any, idx: number) => (
                  <tr key={idx}>
                    <td className="px-3 py-2 font-mono">{p.ts}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                          !p.is_synthetic
                            ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                            : "bg-slate-100 text-slate-700 border border-slate-200"
                        }`}
                      >
                        {!p.is_synthetic ? "Official Data_Pack" : "Synthetic Baseline"}
                      </span>
                    </td>
                    <td className="px-3 py-2">{p.inflow_kl}</td>
                    <td className="px-3 py-2">{p.metered_consumption_kl}</td>
                    <td className="px-3 py-2 font-semibold">{p.night_flow_kl_h}</td>
                    <td className="px-3 py-2">{p.apparent_loss_pct}%</td>
                    <td className="px-3 py-2 font-mono text-slate-500">{(p.flags || []).join(", ")}</td>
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
