"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  PlayCircle,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

const SCENARIO_BUTTONS = [
  { key: "A", title: "Scenario A", desc: "Billing/Commercial Artifact (DMA-JTR-002)" },
  { key: "B", title: "Scenario B", desc: "Sensor Flat vs Reports Conflict (DMA-DHN-003)" },
  { key: "C", title: "Scenario C", desc: "Stale / Offline Telemetry (GUL-014 & MDP-007)" },
  { key: "B+C", title: "Combined B + C", desc: "Conflict + Stale/Offline Together" },
  { key: "D", title: "Scenario D", desc: "Heat-Wave Demand Surge + Real Leak (MDP-007)" },
  { key: "E", title: "Scenario E", desc: "Field Resolution Loop (WO-8831 Closed)" },
];

export default function AdminScenariosPage() {
  const [data, setData] = useState<any>(null);
  const [lastResult, setLastResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch("/api/v1/admin/scenarios");
    setData(res);
  };

  useEffect(() => {
    load();
  }, []);

  const resetBaseline = async () => {
    setBusy(true);
    setMsg(null);
    setLastResult(null);
    try {
      await apiFetch("/api/v1/admin/scenarios/reset", { method: "POST" });
      setMsg("System reset cleanly to official Data_Pack baseline + 90-day historical series.");
      await load();
    } finally {
      setBusy(false);
    }
  };

  const applyScenario = async (key: string) => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await apiFetch(`/api/v1/admin/scenarios/${encodeURIComponent(key)}/apply`, {
        method: "POST",
      });
      setLastResult(res);
      setMsg(`Applied Scenario ${key} through the real ingestion & fusion pipeline (zero hardcoded outcomes).`);
      await load();
    } catch (err: any) {
      setMsg(err?.detail || `Could not apply Scenario ${key}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell
      title="Scenario Replay & Audit"
      subtitle="Replay official NeuraHack scenarios A–E and combined B+C with real before/after priority & confidence diffs"
      allowedRoles={["admin"]}
    >
      <div className="space-y-6">
        {msg && (
          <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{msg}</span>
          </div>
        )}

        {/* Current State + Reset */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-xs space-y-1">
            <div>
              Active Replay Clock: <strong>{data?.replay_clock_bdt || "—"}</strong>
            </div>
            <div>
              Active Scenarios:{" "}
              <strong className="text-sky-800">
                {data?.active_scenarios?.length ? data.active_scenarios.join(" + ") : "Official Baseline"}
              </strong>{" "}
              · Global Ingest: <strong className="uppercase">{data?.global_ingest_status || "ok"}</strong>
            </div>
          </div>
          <button
            onClick={resetBaseline}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset to Official Baseline
          </button>
        </div>

        {/* Scenario Replay Cards */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {SCENARIO_BUTTONS.map((sc) => (
            <div key={sc.key} className="rounded-lg border border-slate-200 bg-white p-4 flex flex-col justify-between">
              <div>
                <div className="text-sm font-bold text-slate-900">{sc.title}</div>
                <p className="mt-1 text-xs text-slate-600">{sc.desc}</p>
              </div>
              <button
                onClick={() => applyScenario(sc.key)}
                disabled={busy}
                className="mt-3 inline-flex items-center justify-center gap-1.5 rounded-md bg-sky-700 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-50"
              >
                <PlayCircle className="h-4 w-4" />
                {busy ? "Running..." : `Replay ${sc.title}`}
              </button>
            </div>
          ))}
        </div>

        {/* Before / After Diff Panel */}
        {lastResult?.diffs && (
          <div className="rounded-lg border border-sky-200 bg-white overflow-hidden">
            <div className="border-b border-sky-200 bg-sky-50 px-4 py-3 text-sm font-bold text-sky-950">
              Before vs After Verification Diff — Scenario {lastResult.scenario}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2">DMA</th>
                    <th className="px-3 py-2">Rank</th>
                    <th className="px-3 py-2">Priority Score</th>
                    <th className="px-3 py-2">Confidence</th>
                    <th className="px-3 py-2">Likely Cause</th>
                    <th className="px-3 py-2">Sensor</th>
                    <th className="px-3 py-2">Degraded / Conflict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {lastResult.diffs.map((d: any) => (
                    <tr key={d.dma_id} className={d.changed ? "bg-amber-50/40" : ""}>
                      <td className="px-3 py-2 font-bold text-slate-900">{d.dma_id}</td>
                      <td className="px-3 py-2">
                        #{d.rank_before} <ArrowRight className="inline h-3 w-3 text-slate-400" /> #{d.rank_after}
                      </td>
                      <td className="px-3 py-2 font-semibold">
                        {d.priority_before} → {d.priority_after}
                      </td>
                      <td className="px-3 py-2">
                        {Math.round(d.confidence_before * 100)}% → {Math.round(d.confidence_after * 100)}%
                      </td>
                      <td className="px-3 py-2">
                        {d.cause_before} → <strong>{d.cause_after}</strong>
                      </td>
                      <td className="px-3 py-2">
                        {d.sensor_before} → <strong>{d.sensor_after}</strong>
                      </td>
                      <td className="px-3 py-2">
                        {d.degraded_after ? "Degraded " : ""}
                        {d.conflict_after ? "Conflict" : !d.degraded_after ? "Normal" : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Load Test Evidence & Audit Log */}
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Concurrency Load-Test Evidence
            </div>
            {data?.load_test_evidence ? (
              <div className="mt-3 space-y-2 text-xs">
                <div className="text-slate-600">
                  Measured on live FastAPI backend (<code>reports/load_test_results.json</code>):
                </div>
                <table className="w-full text-left border border-slate-200">
                  <thead className="bg-slate-50 border-b border-slate-200">
                    <tr>
                      <th className="px-2 py-1.5">Users</th>
                      <th className="px-2 py-1.5">Reqs</th>
                      <th className="px-2 py-1.5">p50 (ms)</th>
                      <th className="px-2 py-1.5">p95 (ms)</th>
                      <th className="px-2 py-1.5">Errors</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {(data.load_test_evidence.levels || []).map((lvl: any) => (
                      <tr key={lvl.concurrency}>
                        <td className="px-2 py-1.5 font-semibold">{lvl.concurrency}</td>
                        <td className="px-2 py-1.5">{lvl.total_requests}</td>
                        <td className="px-2 py-1.5">{lvl.p50_ms}</td>
                        <td className="px-2 py-1.5">{lvl.p95_ms}</td>
                        <td className="px-2 py-1.5">{lvl.error_rate_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-500">
                Load test report not yet generated. Run <code>scripts/run_load_test.py</code> to record real 10/25/50 concurrency numbers.
              </p>
            )}
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-bold text-slate-900">Recent Audit Log</h2>
            <div className="mt-2 max-h-60 overflow-y-auto divide-y divide-slate-200 text-xs">
              {(data?.audit_events || []).slice(0, 20).map((ev: any) => (
                <div key={ev.id} className="py-2">
                  <div className="flex items-center justify-between font-semibold text-slate-800">
                    <span>{ev.action}</span>
                    <span className="font-mono text-[11px] text-slate-500">{ev.actor} ({ev.actor_role})</span>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {ev.target_type}:{ev.target_id} · {ev.created_at}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
