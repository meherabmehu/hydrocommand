"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Edit3, Languages, MessageSquareText, RefreshCw } from "lucide-react";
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

export default function AnalystReportsPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [newDma, setNewDma] = useState("DMA-GUL-014");
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/reports");
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const saveCorrection = async (reportId: string) => {
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/reports/${reportId}/location`, {
        method: "PATCH",
        body: JSON.stringify({
          corrected_dma_id: newDma,
          reason: reason.trim() || "Analyst verified landmark DMA mapping",
        }),
      });
      setEditingId(null);
      setReason("");
      setFeedback(`Audited DMA override saved for ${reportId} (original report preserved).`);
      await load();
    } catch (err: any) {
      setFeedback(err?.detail || "Could not update location");
    }
  };

  return (
    <AppShell
      title="Citizen Report Intelligence"
      subtitle="Bangla / English / Banglish NLP classification, duplicate clustering, and audited location correction"
      allowedRoles={["nrw_analyst", "coordinator", "admin"]}
    >
      <div className="space-y-5">
        {feedback && (
          <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{feedback}</span>
          </div>
        )}

        {/* Top Stats */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Total Raw Reports</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{data?.total_raw_reports ?? "—"}</div>
            <div className="text-[11px] text-slate-500">Original records never deleted</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Deduplicated Clusters</div>
            <div className="mt-1 text-2xl font-bold text-sky-800">{data?.total_deduped_clusters ?? "—"}</div>
            <div className="text-[11px] text-slate-500">Independent evidence events</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Language Support</div>
            <div className="mt-1 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Languages className="h-4 w-4 text-sky-700" /> BN · EN · Banglish
            </div>
            <div className="text-[11px] text-slate-500">Char+word TF-IDF classifier</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4 flex flex-col justify-between">
            <div className="text-xs text-slate-500">Actions</div>
            <button
              onClick={load}
              disabled={loading}
              className="mt-2 inline-flex items-center justify-center gap-1.5 rounded border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh Clusters
            </button>
          </div>
        </div>

        {/* Per-DMA Cluster Summary */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-bold text-slate-900 mb-3">
            Per-DMA Raw vs Deduplicated Evidence Count
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(data?.dma_summaries || {}).map(([dmaId, s]: [string, any]) => (
              <div key={dmaId} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between font-bold text-slate-900">
                  <span>{dmaId}</span>
                  <span className="text-sky-800">{s.independent_report_count} independent</span>
                </div>
                <div className="mt-1 text-slate-600">
                  Raw: {s.raw_report_count} · Leak-related: {s.independent_leak_count}
                </div>
                <div className="mt-1 text-[11px] text-slate-500">
                  NLP Score: {s.report_evidence_score} · Confidence: {Math.round((s.confidence || 0) * 100)}%
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Full Reports Table with Audited Location Override */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <MessageSquareText className="h-4 w-4 text-sky-700" /> All Citizen Reports &amp; NLP Tags
            </div>
            <span className="text-xs text-slate-500">
              Location corrections are audited; original report text &amp; DMA remain immutable.
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2.5">Report ID</th>
                  <th className="px-3 py-2.5">DMA</th>
                  <th className="px-3 py-2.5">Lang</th>
                  <th className="px-3 py-2.5">Message Text</th>
                  <th className="px-3 py-2.5">Predicted Category</th>
                  <th className="px-3 py-2.5">Cluster / Dup</th>
                  <th className="px-3 py-2.5">Correction</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {(data?.reports || []).map((r: any) => (
                  <tr key={r.report_id} className="align-top">
                    <td className="px-3 py-2.5 font-mono font-semibold text-slate-900">{r.report_id}</td>
                    <td className="px-3 py-2.5">
                      <div className="font-semibold text-slate-900">{r.dma_id}</div>
                      {r.corrected_dma_id && (
                        <div className="text-[11px] text-amber-700">
                          Override (orig: {r.original_dma_id})
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 uppercase font-mono text-slate-600">{r.language}</td>
                    <td className="px-3 py-2.5 max-w-md">
                      <div className="text-slate-800">{r.text}</div>
                      {r.location_desc && (
                        <div className="mt-0.5 text-[11px] text-slate-500">{r.location_desc}</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="rounded border border-sky-200 bg-sky-50 px-2 py-0.5 font-medium text-sky-800">
                        {r.predicted_category}
                      </span>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        Urgency: {r.urgency} · Conf: {Math.round((r.category_confidence || 0) * 100)}%
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      {r.is_duplicate ? (
                        <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-800">
                          Duplicate of {r.duplicate_of}
                        </span>
                      ) : (
                        <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-800">
                          Independent ({r.cluster_id})
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      {editingId === r.report_id ? (
                        <div className="space-y-1.5 min-w-[180px]">
                          <select
                            value={newDma}
                            onChange={(e) => setNewDma(e.target.value)}
                            className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                          >
                            {DMAS.map((d) => (
                              <option key={d} value={d}>
                                {d}
                              </option>
                            ))}
                          </select>
                          <input
                            type="text"
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            placeholder="Audit reason..."
                            className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                          />
                          <div className="flex gap-1">
                            <button
                              onClick={() => saveCorrection(r.report_id)}
                              className="rounded bg-sky-700 px-2 py-1 text-[11px] font-semibold text-white"
                            >
                              Save
                            </button>
                            <button
                              onClick={() => setEditingId(null)}
                              className="rounded border border-slate-300 px-2 py-1 text-[11px]"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <button
                          onClick={() => {
                            setEditingId(r.report_id);
                            setNewDma(r.dma_id);
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Edit3 className="h-3 w-3" /> Edit DMA
                        </button>
                      )}
                    </td>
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
