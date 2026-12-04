"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardPlus,
  Info,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge, SensorBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { QueueItem } from "@/lib/types";

function QueueInner() {
  const { user } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const initialDma = params.get("dma");

  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [meta, setMeta] = useState<any>(null);
  const [selectedDmaId, setSelectedDmaId] = useState<string | null>(initialDma);
  const [loading, setLoading] = useState(true);
  const [note, setNote] = useState("");
  const [creating, setCreating] = useState(false);
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async (force = false) => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/v1/queue${force ? "?force_refresh=true" : ""}`);
      setQueue(res.queue || []);
      setMeta(res);
      if (!selectedDmaId && res.queue?.[0]?.dma_id) {
        setSelectedDmaId(res.queue[0].dma_id);
      }
    } catch (err: any) {
      setMessage({ type: "err", text: err?.detail || "Could not load priority queue" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selected = queue.find((q) => q.dma_id === selectedDmaId) || queue[0] || null;
  const canCreateCase = user?.role === "coordinator" || user?.role === "admin";

  const handleCreateCase = async () => {
    if (!selected) return;
    setCreating(true);
    setMessage(null);
    try {
      const res = await apiFetch("/api/v1/cases", {
        method: "POST",
        body: JSON.stringify({
          dma_id: selected.dma_id,
          coordinator_note: note.trim() || `Approved from priority queue (#${selected.rank}, ${selected.cause_label})`,
          safety_boundary_ack: true,
        }),
      });
      setNote("");
      setMessage({
        type: "ok",
        text: `Case ${res.case_id} created in 'reviewed' state. Proceed to Cases & Crews to assign a crew.`,
      });
    } catch (err: any) {
      setMessage({ type: "err", text: err?.detail || "Could not create case" });
    } finally {
      setCreating(false);
    }
  };

  return (
    <AppShell
      title="Priority Queue & Evidence"
      subtitle="Dynamic triage separating Priority Score, Leak Likelihood, and Evidence Confidence"
      allowedRoles={["coordinator", "nrw_analyst", "admin"]}
      degradedBanner={
        meta?.any_model_degraded
          ? `Degraded model mode active (${meta.disabled_roles.join(", ")} disabled) — fallback rules applied.`
          : null
      }
    >
      <div className="space-y-4">
        {message && (
          <div
            className={`flex items-center justify-between gap-3 rounded-md border px-4 py-2.5 text-xs ${
              message.type === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-red-200 bg-red-50 text-red-800"
            }`}
          >
            <span>{message.text}</span>
            {message.type === "ok" && (
              <button
                onClick={() => router.push("/coordinator/cases")}
                className="font-semibold underline shrink-0"
              >
                Open Cases →
              </button>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <div>
            Clock: <strong>{meta?.replay_clock_bdt || "—"}</strong> · Active Scenarios:{" "}
            <strong>{meta?.active_scenarios?.length ? meta.active_scenarios.join(", ") : "Baseline"}</strong>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Recalculate Queue
          </button>
        </div>

        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left: Ranked Table */}
          <div className="lg:col-span-7 overflow-hidden rounded-lg border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">#</th>
                    <th className="px-3 py-2.5 font-semibold">DMA</th>
                    <th className="px-3 py-2.5 font-semibold">Priority</th>
                    <th className="px-3 py-2.5 font-semibold">Leak Prob</th>
                    <th className="px-3 py-2.5 font-semibold">Confidence</th>
                    <th className="px-3 py-2.5 font-semibold">Sensor</th>
                    <th className="px-3 py-2.5 font-semibold">Likely Cause</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {queue.map((item) => {
                    const active = selected?.dma_id === item.dma_id;
                    return (
                      <tr
                        key={item.dma_id}
                        onClick={() => setSelectedDmaId(item.dma_id)}
                        className={`cursor-pointer transition-colors ${
                          active ? "bg-sky-50" : "hover:bg-slate-50"
                        }`}
                      >
                        <td className="px-3 py-3 font-bold text-slate-900">{item.rank}</td>
                        <td className="px-3 py-3">
                          <div className="font-bold text-slate-900">{item.dma_id}</div>
                          <div className="text-[11px] text-slate-500">{item.dma_name}</div>
                        </td>
                        <td className="px-3 py-3">
                          <PriorityBadge level={item.priority_level} score={item.priority_score} />
                        </td>
                        <td className="px-3 py-3 font-semibold text-slate-800">
                          {Math.round(item.leak_likelihood * 100)}%
                        </td>
                        <td className="px-3 py-3">
                          <ConfidenceBadge level={item.confidence_level} value={item.confidence} />
                        </td>
                        <td className="px-3 py-3">
                          <SensorBadge status={item.sensor_status} />
                        </td>
                        <td className="px-3 py-3">
                          <div className="font-medium text-slate-800">{item.cause_label}</div>
                          {item.conflict_detected && (
                            <span className="text-[11px] font-medium text-amber-700">Conflict flagged</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Right: Full Evidence Breakdown */}
          <div className="lg:col-span-5 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            {selected ? (
              <>
                <div className="border-b border-slate-200 pb-3">
                  <div className="text-xs text-slate-500">
                    Rank #{selected.rank} · {selected.zone} · Policy {selected.policy_version}
                  </div>
                  <h2 className="text-base font-bold text-slate-900">
                    {selected.dma_id} — {selected.dma_name}
                  </h2>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <PriorityBadge level={selected.priority_level} score={selected.priority_score} />
                    <ConfidenceBadge level={selected.confidence_level} value={selected.confidence} />
                    <SensorBadge status={selected.sensor_status} />
                  </div>
                </div>

                {/* Plain Summary */}
                <div className="text-xs leading-relaxed text-slate-700">{selected.evidence_summary_en}</div>

                {/* Conflict / Degraded Callouts */}
                {selected.conflict_detected && (
                  <div className="flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>Conflicting Signals:</strong> {selected.conflict_summary}
                    </div>
                  </div>
                )}

                {selected.degraded_mode && (
                  <div className="flex items-start gap-2 rounded border border-slate-300 bg-slate-100 p-3 text-xs text-slate-800">
                    <Info className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>Degraded Mode:</strong> {selected.degraded_reason}
                    </div>
                  </div>
                )}

                {/* Uncertainty & Freshness */}
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                  <div>
                    <strong>Uncertainty &amp; Freshness:</strong> {selected.uncertainty_note}
                  </div>
                  <div className="mt-1 text-[11px] text-slate-500">
                    Latest Sensor Timestamp (UTC): {selected.latest_metric_ts || "None"} · Source:{" "}
                    {selected.data_source_mix}
                  </div>
                </div>

                {/* Contributing Factors */}
                <div>
                  <div className="text-xs font-bold text-slate-900">Contributing Factors</div>
                  <div className="mt-1.5 space-y-1.5">
                    {selected.contributing_factors.map((f, i) => (
                      <div key={i} className="rounded border border-slate-200 px-3 py-2 text-xs">
                        <div className="flex items-center justify-between font-semibold text-slate-800">
                          <span>{f.signal}</span>
                          <span className="text-sky-800">{f.value}</span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-500">{f.detail}</div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Alternative Explanations */}
                <div>
                  <div className="text-xs font-bold text-slate-900">Alternative Explanations</div>
                  <ul className="mt-1 list-disc pl-4 space-y-1 text-xs text-slate-600">
                    {selected.alternative_explanations.map((alt, idx) => (
                      <li key={idx}>{alt}</li>
                    ))}
                  </ul>
                </div>

                {/* Recommended Crew */}
                {selected.recommended_crew && (
                  <div className="rounded border border-sky-200 bg-sky-50/70 p-3 text-xs">
                    <div className="font-bold text-sky-900">
                      Recommended Crew Fit: {selected.recommended_crew.crew_id} ({selected.recommended_crew.crew_name})
                    </div>
                    <div className="mt-1 text-sky-800">
                      Shift: {selected.recommended_crew.shift} · Zone Match:{" "}
                      {selected.recommended_crew.zone_match ? "Yes" : "Cross-zone"} · Skills:{" "}
                      {selected.recommended_crew.skills.join(", ")}
                    </div>
                  </div>
                )}

                {/* Bangla Alert */}
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-800">Bangla Operational Alert</div>
                  <p className="mt-1 leading-relaxed text-slate-700">{selected.alert_bn}</p>
                </div>

                {/* Human Approval Action */}
                <div className="border-t border-slate-200 pt-3">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <ShieldCheck className="h-4 w-4 text-emerald-600" /> Human Decision Boundary
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">{selected.safety_boundary_note}</p>

                  {canCreateCase ? (
                    <div className="mt-3 space-y-2">
                      <textarea
                        rows={2}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder="Optional coordinator review note before opening case..."
                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs focus:border-sky-600 focus:outline-none"
                      />
                      <button
                        onClick={handleCreateCase}
                        disabled={creating}
                        className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-sky-700 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
                      >
                        <ClipboardPlus className="h-4 w-4" />
                        {creating ? "Creating Case..." : `Approve & Open Case for ${selected.dma_id}`}
                      </button>
                    </div>
                  ) : (
                    <div className="mt-2 inline-flex items-center gap-1.5 rounded bg-slate-100 px-2.5 py-1.5 text-xs text-slate-600">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Read-only view for NRW Analyst (Coordinators approve &amp; dispatch).
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="text-sm text-slate-500">Select a DMA from the priority queue.</div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}

export default function CoordinatorQueuePage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-600">Loading priority queue...</div>}>
      <QueueInner />
    </Suspense>
  );
}
