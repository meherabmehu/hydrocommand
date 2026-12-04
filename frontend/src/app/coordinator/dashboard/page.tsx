"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  RefreshCw,
  ShieldAlert,
  Users,
  WifiOff,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge, SensorBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { QueueItem } from "@/lib/types";

export default function CoordinatorDashboardPage() {
  const { lang } = useAuth();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch("/api/v1/dashboard");
      setData(res);
    } catch (err: any) {
      setError(err?.detail || "Could not load dashboard");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const kpis = data?.kpis;
  const topQueue: QueueItem[] = data?.top_priority || [];
  const degradedBanner =
    data?.any_model_degraded || (kpis && kpis.degraded_dmas > 0)
      ? `Partial degraded mode active: ${kpis?.degraded_dmas || 0} DMA(s) have delayed/offline telemetry${
          data?.disabled_roles?.length ? ` · Disabled models: ${data.disabled_roles.join(", ")}` : ""
        }. Confidence is capped and human verification is required.`
      : null;

  return (
    <AppShell
      title={lang === "bn" ? "কন্ট্রোল রুম কমান্ড ড্যাশবোর্ড" : "Control Room Command Dashboard"}
      subtitle={
        data
          ? `Replay Clock: ${data.replay_clock_bdt} · Active Scenarios: ${
              data.active_scenarios?.length ? data.active_scenarios.join(", ") : "Official Baseline"
            }`
          : "Live multi-signal operational triage"
      }
      allowedRoles={["coordinator", "nrw_analyst", "admin"]}
      degradedBanner={degradedBanner}
    >
      <div className="space-y-6">
        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {/* Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-slate-500">
            Decision-support view: all crew dispatches require explicit coordinator approval.
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={load}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <Link
              href="/coordinator/queue"
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-800"
            >
              Full Priority Queue <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Urgent / High DMAs</span>
              <ShieldAlert className="h-4 w-4 text-red-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {kpis ? kpis.urgent_or_high_dmas : "—"}
              <span className="ml-1.5 text-xs font-normal text-slate-500">/ {kpis?.total_dmas ?? 8}</span>
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {kpis ? `${kpis.conflict_dmas} conflict(s) needing review` : "Loading..."}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Sensor Health</span>
              <WifiOff className="h-4 w-4 text-amber-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {kpis ? kpis.live_dmas : "—"}
              <span className="ml-1.5 text-xs font-normal text-slate-500">Live</span>
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {kpis ? `${kpis.degraded_dmas} stale/offline DMA(s)` : "Loading..."}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Open Cases</span>
              <Clock className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {kpis ? kpis.open_cases : "—"}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {kpis ? `${kpis.total_cases} total tracked` : "Loading..."}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Field Crews Ready</span>
              <Users className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {kpis ? kpis.available_crews : "—"}
              <span className="ml-1.5 text-xs font-normal text-slate-500">/ {kpis?.total_crews ?? 4}</span>
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {kpis ? `${kpis.total_citizen_reports} citizen reports logged` : "Loading..."}
            </div>
          </div>
        </div>

        {/* Main 2-column content */}
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Top Priority Action Queue */}
          <div className="lg:col-span-8 rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  {lang === "bn" ? "সর্বোচ্চ অগ্রাধিকার তালিকা" : "Top Priority DMAs to Check First"}
                </h2>
                <p className="text-xs text-slate-500">
                  Ranked dynamically by physical loss risk, citizen confirmation, criticality, and confidence.
                </p>
              </div>
              <Link href="/coordinator/map" className="text-xs font-semibold text-sky-700 hover:underline">
                View on Map →
              </Link>
            </div>

            <div className="divide-y divide-slate-200">
              {loading && !data ? (
                <div className="p-6 text-sm text-slate-500">Evaluating multi-signal priorities...</div>
              ) : (
                topQueue.map((item) => (
                  <div key={item.dma_id} className="p-4 sm:px-5 hover:bg-slate-50/70">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white">
                            {item.rank}
                          </span>
                          <span className="text-sm font-bold text-slate-900">
                            {item.dma_id} — {item.dma_name}
                          </span>
                          <PriorityBadge level={item.priority_level} score={item.priority_score} />
                          <ConfidenceBadge level={item.confidence_level} value={item.confidence} />
                          <SensorBadge status={item.sensor_status} />
                        </div>
                        <div className="mt-1.5 text-xs font-medium text-slate-800">
                          Likely Cause: <span className="text-sky-800">{item.cause_label}</span> · Leak Likelihood:{" "}
                          <strong>{Math.round(item.leak_likelihood * 100)}%</strong>
                        </div>
                      </div>
                      <Link
                        href={`/coordinator/queue?dma=${item.dma_id}`}
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Inspect Evidence
                      </Link>
                    </div>

                    <p className="mt-2 text-xs leading-relaxed text-slate-600">{item.evidence_summary_en}</p>

                    {item.conflict_detected && (
                      <div className="mt-2 flex items-center gap-1.5 rounded border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>{item.conflict_summary}</span>
                      </div>
                    )}

                    <div className="mt-2 rounded bg-slate-50 px-3 py-1.5 text-xs text-slate-700 border border-slate-200">
                      <strong>Recommended Next Step:</strong> {item.recommended_action}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Right Column: Bangla Operational Alerts & Crew Readiness */}
          <div className="lg:col-span-4 space-y-6">
            <div className="rounded-lg border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-3">
                <h2 className="text-sm font-bold text-slate-900">
                  Bangla Operator Alerts (বাংলা সতর্কতা)
                </h2>
                <p className="text-xs text-slate-500">Evidence-grounded alerts generated strictly from live signals.</p>
              </div>
              <div className="divide-y divide-slate-200 p-4 space-y-3">
                {topQueue.slice(0, 3).map((item) => (
                  <div key={`bn-${item.dma_id}`} className="pt-3 first:pt-0">
                    <div className="text-xs font-semibold text-slate-700">
                      #{item.rank} {item.dma_id} ({item.dma_name})
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-800">{item.alert_bn}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
                <h2 className="text-sm font-bold text-slate-900">Field Crew Readiness</h2>
                <Link href="/coordinator/cases" className="text-xs font-medium text-sky-700 hover:underline">
                  Manage
                </Link>
              </div>
              <div className="divide-y divide-slate-200">
                {(data?.crews || []).map((c: any) => (
                  <div key={c.crew_id} className="flex items-center justify-between px-4 py-2.5 text-xs">
                    <div>
                      <div className="font-semibold text-slate-900">
                        {c.crew_id} · {c.name}
                      </div>
                      <div className="text-slate-500">
                        {c.home_zone} · {c.shift} shift
                      </div>
                    </div>
                    <div className="text-right">
                      <span
                        className={`inline-block rounded px-2 py-0.5 font-medium capitalize ${
                          c.availability === "available"
                            ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                            : "bg-amber-50 text-amber-800 border border-amber-200"
                        }`}
                      >
                        {c.availability}
                      </span>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {c.active_case_count}/{c.max_active_cases} active
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
