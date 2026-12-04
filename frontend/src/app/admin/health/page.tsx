"use client";

import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu, Database, RefreshCw, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SensorBadge } from "@/components/Badges";
import { apiFetch, getStoredToken } from "@/lib/api";

const ROLES_TOGGLE = [
  { key: "temporal", apiKey: "temporal_water_loss", label: "Role 1: Temporal Water Loss" },
  { key: "hydraulic", apiKey: "hydraulic_operational_stress", label: "Role 2: Hydraulic & Cause" },
  { key: "nlp", apiKey: "citizen_report_nlp", label: "Role 3: Citizen Report NLP" },
  { key: "impact", apiKey: "impact_and_crew_prioritization", label: "Role 4: Impact & Crew Ranker" },
];

export default function AdminHealthPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/admin/health");
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!getStoredToken()) return;
    load();
  }, []);

  const roleHealthMap: Record<string, any> = data?.models?.roles || {};
  const disabledRoles: string[] = ROLES_TOGGLE.filter((r) => {
    const info = roleHealthMap[r.apiKey];
    return Boolean(info && (info.disabled_by_fault_test || info.status === "unavailable"));
  }).map((r) => r.key);
  const readOnly: boolean = Boolean(data?.read_only_mode);
  const tel = data?.runtime_metrics || {};

  const toggleRole = async (roleKey: string) => {
    setBusy(true);
    setMsg(null);
    const next = disabledRoles.includes(roleKey)
      ? disabledRoles.filter((r) => r !== roleKey)
      : [...disabledRoles, roleKey];
    try {
      await apiFetch("/api/v1/admin/resilience/toggle", {
        method: "POST",
        body: JSON.stringify({ disabled_roles: next, read_only_mode: readOnly }),
      });
      setMsg(
        next.length
          ? `Fault simulation updated: disabled [${next.join(", ")}]. Queue safely falls back to remaining signals.`
          : "All 4 intelligence modules restored to active status."
      );
      await load();
    } finally {
      setBusy(false);
    }
  };

  const toggleReadOnly = async () => {
    setBusy(true);
    setMsg(null);
    try {
      await apiFetch("/api/v1/admin/resilience/toggle", {
        method: "POST",
        body: JSON.stringify({ disabled_roles: disabledRoles, read_only_mode: !readOnly }),
      });
      setMsg(
        !readOnly
          ? "Read-Only Degraded Mode ENABLED: write mutations return safe HTTP 503."
          : "Read-Only Degraded Mode disabled: normal write workflows restored."
      );
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell
      title="System Health & Monitoring"
      subtitle="Live database, model availability, per-DMA sensor freshness, latency telemetry, and resilience controls"
      allowedRoles={["admin"]}
      degradedBanner={
        data?.overall_status === "degraded"
          ? `System Status: DEGRADED — Disabled models: ${
              disabledRoles.length ? disabledRoles.join(", ") : "none"
            } · Read-Only Mode: ${readOnly ? "ON" : "OFF"} · Global Ingest: ${data?.global_ingest_status}`
          : null
      }
    >
      <div className="space-y-6">
        {msg && <div className="rounded-md border border-sky-200 bg-sky-50 px-4 py-2.5 text-xs text-sky-900">{msg}</div>}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs text-slate-600">
            Clock (UTC): <strong>{data?.replay_clock || "—"}</strong> · Global Ingest:{" "}
            <strong className="uppercase">{data?.global_ingest_status || "—"}</strong>
          </div>
          <div className="flex items-center gap-2">
            <a
              href="/backend-metrics"
              target="_blank"
              rel="noreferrer"
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Prometheus /metrics ↗
            </a>
            <button
              onClick={load}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Database Health</span>
              <Database className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="mt-2 text-lg font-bold text-slate-900 uppercase">
              {data ? (data.database_connected ? "CONNECTED" : "ERROR") : "—"}
            </div>
            <div className="text-[11px] text-slate-500">
              Overall: {data?.overall_status || "—"} · {data?.sensors?.length ?? 8} sensors
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>API Latency (p50 / p95)</span>
              <Activity className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-2 text-lg font-bold text-slate-900">
              {tel.latency_ms?.p50 ?? tel.p50_latency_ms ?? 0}ms / {tel.latency_ms?.p95 ?? tel.p95_latency_ms ?? 0}ms
            </div>
            <div className="text-[11px] text-slate-500">
              {tel.total_requests ?? 0} reqs · {tel.error_rate_pct ?? 0}% errors
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Active AI Modules</span>
              <Cpu className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-2 text-lg font-bold text-slate-900">{4 - disabledRoles.length} / 4 Online</div>
            <div className="text-[11px] text-slate-500">Fallbacks triggered: {tel.fallback_activations ?? 0}</div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Write Protection</span>
              <ShieldAlert className={`h-4 w-4 ${readOnly ? "text-amber-600" : "text-emerald-600"}`} />
            </div>
            <div className="mt-2 text-lg font-bold text-slate-900">{readOnly ? "Read-Only" : "Read / Write"}</div>
            <div className="text-[11px] text-slate-500">Rejected rows: {data?.counters?.rejected_records_total ?? 0}</div>
          </div>
        </div>

        {/* Resilience Controls */}
        <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Resilience &amp; Partial Failure Controls</h2>
              <p className="text-xs text-slate-500">
                Simulate an individual intelligence module outage or read-only degraded state and verify safe fallback across the platform.
              </p>
            </div>
            <button
              disabled={busy}
              onClick={toggleReadOnly}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold border ${
                readOnly
                  ? "border-amber-400 bg-amber-100 text-amber-900"
                  : "border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {readOnly ? "Disable Read-Only Mode" : "Enable Read-Only Degraded Mode"}
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {ROLES_TOGGLE.map((r) => {
              const info = roleHealthMap[r.apiKey];
              const isDown = disabledRoles.includes(r.key);
              return (
                <div
                  key={r.key}
                  className={`rounded-md border p-3 text-xs ${
                    isDown ? "border-amber-300 bg-amber-50" : "border-slate-200 bg-slate-50"
                  }`}
                >
                  <div className="font-semibold text-slate-900">{r.label}</div>
                  <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                    {info?.model_version || "—"}
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-[11px]">
                    {isDown ? (
                      <span className="text-amber-800 font-medium inline-flex items-center gap-1">
                        <AlertTriangle className="h-3 w-3" /> Simulated Outage (Fallback)
                      </span>
                    ) : (
                      <span className="text-emerald-700 font-medium inline-flex items-center gap-1">
                        <CheckCircle2 className="h-3 w-3" /> Active &amp; Healthy
                      </span>
                    )}
                  </div>
                  <button
                    disabled={busy}
                    onClick={() => toggleRole(r.key)}
                    className="mt-2.5 w-full rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    {isDown ? "Restore Module" : "Simulate Outage"}
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {/* Sensor Freshness Table */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
            Per-DMA Telemetry Sensor Freshness
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2.5">Sensor ID</th>
                  <th className="px-3 py-2.5">DMA</th>
                  <th className="px-3 py-2.5">Feed Status</th>
                  <th className="px-3 py-2.5">Last Live At (UTC)</th>
                  <th className="px-3 py-2.5">Status Updated At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {(data?.sensors || []).map((row: any) => (
                  <tr key={row.sensor_id}>
                    <td className="px-3 py-2.5 font-mono text-slate-800">{row.sensor_id}</td>
                    <td className="px-3 py-2.5 font-semibold text-slate-900">{row.dma_id}</td>
                    <td className="px-3 py-2.5"><SensorBadge status={row.feed_status} /></td>
                    <td className="px-3 py-2.5 font-mono">{row.last_live_at || "—"}</td>
                    <td className="px-3 py-2.5 font-mono text-slate-500">{row.status_updated_at || "—"}</td>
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
