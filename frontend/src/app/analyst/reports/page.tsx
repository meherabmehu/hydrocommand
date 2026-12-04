"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Edit3, Languages, MessageSquareText, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, getStoredToken } from "@/lib/api";

export default function AnalystReportsPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [newDma, setNewDma] = useState("DMA-GUL-014");
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async () => {
    if (!getStoredToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/reports");
      setData(res);
    } catch {
      // Redirect handled by AppShell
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
          dma_id: newDma,
          reason: reason.trim() || "Analyst verified landmark DMA mapping",
        }),
      });
      setEditingId(null);
      setReason("");
      setFeedback(`Audited DMA override saved for ${reportId} (original report text & hint preserved).`);
      await load();
    } catch (err: any) {
      setFeedback(err?.detail || "Could not update location");
    }
  };

  const sum = data?.summary || {};
  const dmas: Array<{ dma_id: string; name: string }> = data?.dmas || [];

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

        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Total Raw Reports</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{sum.total_reports ?? "—"}</div>
            <div className="text-[11px] text-slate-500">Originals never deleted</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Unique Independent</div>
            <div className="mt-1 text-2xl font-bold text-sky-800">{sum.unique_reports ?? "—"}</div>
            <div className="text-[11px] text-slate-500">{sum.duplicates_identified ?? 0} duplicate(s) linked</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Language Support</div>
            <div className="mt-1 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Languages className="h-4 w-4 text-sky-700" /> BN · EN · Banglish
            </div>
            <div className="text-[11px] text-slate-500">
              Ambiguous locs: {sum.ambiguous_location_reports ?? 0} · Mislabeled lang: {sum.mislabeled_language_reports ?? 0}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4 flex flex-col justify-between">
            <div className="text-xs text-slate-500">Clusters ({data?.clusters?.length || 0})</div>
            <button
              onClick={load}
              disabled={loading}
              className="mt-2 inline-flex items-center justify-center gap-1.5 rounded border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh Clusters
            </button>
          </div>
        </div>

        {/* Clusters */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-bold text-slate-900 mb-3">
            Deduplicated Complaint Clusters (Raw Count vs Independent Evidence)
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(data?.clusters || []).map((c: any) => (
              <div key={c.cluster_id} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between font-bold text-slate-900">
                  <span>{c.dma_id || "Ambiguous"} ({c.dma_name})</span>
                  <span className="text-sky-800">{c.independent_evidence_count} indep.</span>
                </div>
                <div className="mt-1 text-slate-600">
                  Raw: {c.raw_report_count} · Dups: {c.duplicate_count} · Issue: <strong>{c.issue_category}</strong>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-600 line-clamp-2">{c.representative_text}</p>
              </div>
            ))}
          </div>
        </div>

        {/* All Raw Reports Table */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <MessageSquareText className="h-4 w-4 text-sky-700" /> All Citizen Reports &amp; NLP Classification
            </div>
            <span className="text-xs text-slate-500">
              Location corrections are audited; original report text &amp; DMA hint remain immutable.
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2.5">Report ID</th>
                  <th className="px-3 py-2.5">Resolved DMA</th>
                  <th className="px-3 py-2.5">Lang</th>
                  <th className="px-3 py-2.5">Message Text</th>
                  <th className="px-3 py-2.5">Issue Category</th>
                  <th className="px-3 py-2.5">Cluster / Dup</th>
                  <th className="px-3 py-2.5">Correction</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {(data?.reports || []).map((r: any) => {
                  const dupOf = r.duplicate_of || r.inferred_duplicate_of;
                  return (
                    <tr key={r.report_id} className="align-top">
                      <td className="px-3 py-2.5 font-mono font-semibold text-slate-900">{r.report_id}</td>
                      <td className="px-3 py-2.5">
                        <div className="font-semibold text-slate-900">{r.resolved_dma_id || "Ambiguous"}</div>
                        {r.location_ambiguous && (
                          <div className="mt-0.5 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
                            Needs location review
                          </div>
                        )}
                        {r.location_override_by && (
                          <div className="text-[11px] text-amber-700">
                            Audited override by {r.location_override_by} (hint: {r.dma_id_hint || "none"})
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="uppercase font-mono text-slate-600">{r.language}</div>
                        {r.language_mislabeled && (
                          <div className="mt-0.5 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
                            Detected: {r.detected_language}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 max-w-md">
                        <div className="text-slate-800">{r.text}</div>
                        {r.landmark && <div className="mt-0.5 text-[11px] text-slate-500">Landmark: {r.landmark}</div>}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="rounded border border-sky-200 bg-sky-50 px-2 py-0.5 font-medium text-sky-800">
                          {r.issue_category || "unclassified"}
                        </span>
                        <div className="mt-0.5 text-[11px] text-slate-500 capitalize">Severity: {r.severity_est || "med"}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        {dupOf ? (
                          <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-800">
                            Duplicate of {dupOf}
                          </span>
                        ) : (
                          <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-800">
                            Independent ({r.cluster_id || "new"})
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
                              {dmas.map((d) => (
                                <option key={d.dma_id} value={d.dma_id}>
                                  {d.dma_id} — {d.name}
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
                              setNewDma(r.resolved_dma_id || "DMA-GUL-014");
                            }}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Edit3 className="h-3 w-3" /> Edit DMA
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
