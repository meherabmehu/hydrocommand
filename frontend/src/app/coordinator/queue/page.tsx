"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertTriangle, CheckCircle2, ClipboardPlus, Info, RefreshCw, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge, SensorBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function confLevel(c: number) {
  if (c >= 0.72) return "high";
  if (c >= 0.45) return "medium";
  return "low";
}

function QueueInner() {
  const { user } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const initialDma = params.get("dma");

  const [queue, setQueue] = useState<any[]>([]);
  const [meta, setMeta] = useState<any>(null);
  const [selectedDmaId, setSelectedDmaId] = useState<string | null>(initialDma);
  const [loading, setLoading] = useState(true);
  const [note, setNote] = useState("");
  const [creating, setCreating] = useState(false);
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async (force = false) => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/v1/queue${force ? "?refresh=true" : ""}`);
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
          title: `Investigation: ${selected.dma_name} (${selected.issue_label})`,
          suspected_issue: selected.suspected_issue || "physical_leak",
          priority_level: selected.risk_level || "medium",
          instructions:
            note.trim() ||
            selected.explanation?.recommended_next_step ||
            `Opened from priority queue (#${selected.rank})`,
        }),
      });
      setNote("");
      setMessage({
        type: "ok",
        text: `Case ${res.case_id} created in '${res.status}' state. Proceed to Cases & Crews to review and dispatch.`,
      });
      await load(true);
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
        meta?.disabled_roles?.length
          ? `Degraded model mode active (${meta.disabled_roles.join(", ")} disabled) — safe fallback rules applied.`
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
              <button onClick={() => router.push("/coordinator/cases")} className="font-semibold underline shrink-0">
                Open Cases →
              </button>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <div>
            Clock (UTC): <strong>{meta?.replay_clock || "—"}</strong> · Active Scenarios:{" "}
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
                        className={`cursor-pointer transition-colors ${active ? "bg-sky-50" : "hover:bg-slate-50"}`}
                      >
                        <td className="px-3 py-3 font-bold text-slate-900">{item.rank}</td>
                        <td className="px-3 py-3">
                          <div className="font-bold text-slate-900">{item.dma_id}</div>
                          <div className="text-[11px] text-slate-500">{item.dma_name}</div>
                        </td>
                        <td className="px-3 py-3">
                          <PriorityBadge level={item.risk_level} score={item.operational_priority} />
                        </td>
                        <td className="px-3 py-3 font-semibold text-slate-800">
                          {Math.round(((item.issue_likelihood ?? item.leak_likelihood) || 0) * 100)}%
                        </td>
                        <td className="px-3 py-3">
                          <ConfidenceBadge level={confLevel(item.confidence)} value={item.confidence} />
                        </td>
                        <td className="px-3 py-3">
                          <SensorBadge status={item.data_freshness?.feed_status || "live"} />
                        </td>
                        <td className="px-3 py-3">
                          <div className="font-medium text-slate-800">{item.issue_label}</div>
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

          <div className="lg:col-span-5 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            {selected ? (
              <>
                <div className="border-b border-slate-200 pb-3">
                  <div className="text-xs text-slate-500">
                    Rank #{selected.rank} · Zone {selected.zone_code} · Policy {meta?.policy_version || "v1.2"}
                  </div>
                  <h2 className="text-base font-bold text-slate-900">
                    {selected.dma_id} — {selected.dma_name}
                  </h2>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <PriorityBadge level={selected.risk_level} score={selected.operational_priority} />
                    <ConfidenceBadge level={confLevel(selected.confidence)} value={selected.confidence} />
                    <SensorBadge status={selected.data_freshness?.feed_status || "live"} />
                  </div>
                </div>

                {selected.explanation?.recommended_next_step && (
                  <div className="rounded border border-sky-200 bg-sky-50/70 p-3 text-xs text-sky-950">
                    <strong>Recommended Safe Next Step:</strong> {selected.explanation.recommended_next_step}
                  </div>
                )}

                {selected.conflict_detected && (
                  <div className="flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>Where Signals Disagree:</strong>{" "}
                      {selected.explanation?.what_signals_disagree || selected.explanation?.conflicting_evidence?.[0] || "Telemetry vs citizen reports disagree."}
                    </div>
                  </div>
                )}

                {!selected.conflict_detected && selected.explanation?.what_signals_disagree && (
                  <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                    <strong>Signal Agreement:</strong> {selected.explanation.what_signals_disagree}
                  </div>
                )}

                {selected.degraded_mode && (
                  <div className="flex items-start gap-2 rounded border border-slate-300 bg-slate-100 p-3 text-xs text-slate-800">
                    <Info className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>Degraded Mode:</strong> Telemetry is {selected.data_freshness?.feed_status}; confidence is capped and human verification is required.
                    </div>
                  </div>
                )}

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
                  <div>
                    <strong>Confidence &amp; Caveat:</strong>{" "}
                    {selected.explanation?.confidence_explanation || "Standard sensor freshness."}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Observation Time (UTC): {selected.data_freshness?.latest_metric_ts || "None"} · Last Live:{" "}
                    {selected.data_freshness?.last_live_at || "Live"} · Staleness:{" "}
                    {selected.data_freshness?.staleness_minutes ?? 0} min
                    {selected.data_freshness?.flags_updated_at
                      ? ` · Flags Overlay: ${selected.data_freshness.flags_updated_at}`
                      : ""}
                  </div>
                </div>

                {selected.explanation?.supporting_evidence?.length > 0 && (
                  <div>
                    <div className="text-xs font-bold text-slate-900">Contributing Factors &amp; Evidence</div>
                    <ul className="mt-1.5 space-y-1.5 text-xs">
                      {selected.explanation.supporting_evidence.map((f: any, i: number) => (
                        <li key={i} className="rounded border border-slate-200 px-3 py-2 text-slate-700">
                          {typeof f === "string" ? f : `${f.factor || f.signal}: ${f.detail || f.value}`}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {selected.explanation?.alternatives_considered?.length > 0 && (
                  <div>
                    <div className="text-xs font-bold text-slate-900">Alternatives Considered</div>
                    <ul className="mt-1 list-disc pl-4 space-y-1 text-xs text-slate-600">
                      {selected.explanation.alternatives_considered.map((alt: string, idx: number) => (
                        <li key={idx}>{alt}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {selected.crew_recommendation && (
                  <div className="rounded border border-sky-200 bg-sky-50/70 p-3 text-xs">
                    <div className="font-bold text-sky-900">
                      Recommended Crew Fit:{" "}
                      {selected.crew_recommendation.recommended_crew_id
                        ? `${selected.crew_recommendation.recommended_crew_id} (${selected.crew_recommendation.recommended_crew_name || ""})`
                        : "Manual Coordinator Assignment Required"}
                    </div>
                    <div className="mt-1 text-sky-800">
                      {selected.crew_recommendation.reason || "Evaluated against shift, zone, skill, and remaining crew capacity."}
                    </div>
                  </div>
                )}

                {selected.explanation?.bangla_alert && (
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="font-bold text-slate-800">Bangla Operational Alert (বাংলা সতর্কবার্তা)</div>
                    <p className="mt-1 leading-relaxed text-slate-700">{selected.explanation.bangla_alert}</p>
                  </div>
                )}

                <div className="border-t border-slate-200 pt-3">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <ShieldCheck className="h-4 w-4 text-emerald-600" /> What Humans Still Have to Decide
                  </div>
                  {selected.explanation?.human_decision_boundary?.length > 0 ? (
                    <ul className="mt-1.5 list-disc pl-4 space-y-1 text-[11px] text-slate-600">
                      {selected.explanation.human_decision_boundary.map((item: string, idx: number) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-[11px] text-slate-500">
                      Decision-support only: no automatic valve control, billing changes, or unapproved dispatch.
                    </p>
                  )}

                  {canCreateCase ? (
                    <div className="mt-3 space-y-2">
                      <textarea
                        rows={2}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        placeholder="Optional coordinator review instructions before opening case..."
                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs focus:border-sky-600 focus:outline-none"
                      />
                      <button
                        onClick={handleCreateCase}
                        disabled={creating}
                        className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-sky-700 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
                      >
                        <ClipboardPlus className="h-4 w-4" />
                        {creating ? "Creating Case..." : `Open Investigation Case for ${selected.dma_id}`}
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
