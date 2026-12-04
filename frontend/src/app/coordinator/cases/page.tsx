"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  RefreshCw,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CaseStatusBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import type { CaseItem, CrewItem } from "@/lib/types";

export default function CoordinatorCasesPage() {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [crews, setCrews] = useState<CrewItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [assignCrewId, setAssignCrewId] = useState<string>("");
  const [actionNote, setActionNote] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const [cRes, crRes] = await Promise.all([apiFetch("/api/v1/cases"), apiFetch("/api/v1/crews")]);
      setCases(cRes.cases || []);
      setCrews(crRes.crews || []);
      if (!selectedId && cRes.cases?.[0]?.case_id) {
        setSelectedId(cRes.cases[0].case_id);
      }
      if (!assignCrewId && crRes.crews?.[0]?.crew_id) {
        setAssignCrewId(crRes.crews[0].crew_id);
      }
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Could not load cases & crews" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selected = cases.find((c) => c.case_id === selectedId) || cases[0] || null;

  const runAction = async (fn: () => Promise<any>, okText: string) => {
    setBusy(true);
    setFeedback(null);
    try {
      await fn();
      setActionNote("");
      setFeedback({ type: "ok", text: okText });
      await load();
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Action failed" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell
      title="Case & Crew Management"
      subtitle="Persistent case state machine with human approval, crew capacity enforcement, and full audit trail"
      allowedRoles={["coordinator", "admin"]}
    >
      <div className="space-y-5">
        {feedback && (
          <div
            className={`flex items-center gap-2 rounded-md border px-4 py-2.5 text-xs ${
              feedback.type === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-red-200 bg-red-50 text-red-800"
            }`}
          >
            {feedback.type === "ok" ? (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
        )}

        {/* Crew Roster Bar */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900">Field Crew Capacity &amp; Constraints</h2>
            <button
              onClick={load}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {crews.map((cr) => (
              <div key={cr.crew_id} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{cr.crew_id}</span>
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-medium capitalize ${
                      cr.availability === "available"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {cr.availability}
                  </span>
                </div>
                <div className="mt-1 font-medium text-slate-700">{cr.name}</div>
                <div className="mt-1 text-slate-500">
                  Zone: {cr.home_zone} · Shift: {cr.shift} · Active: {cr.active_case_count}/{cr.max_active_cases}
                </div>
                <div className="mt-1 text-[11px] text-slate-500">Skills: {cr.skills.join(", ")}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Cases List + Detail */}
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-6 overflow-hidden rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
              All Tracked Cases ({cases.length})
            </div>
            <div className="divide-y divide-slate-200 max-h-[560px] overflow-y-auto">
              {cases.map((c) => (
                <button
                  key={c.case_id}
                  onClick={() => setSelectedId(c.case_id)}
                  className={`w-full text-left px-4 py-3 text-xs transition-colors ${
                    selected?.case_id === c.case_id ? "bg-sky-50" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{c.case_id}</span>
                    <CaseStatusBadge status={c.status} />
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-slate-600">
                    <span>DMA: <strong>{c.dma_id}</strong></span>
                    <span>· Priority: <strong>{c.priority_score}</strong></span>
                    {c.work_order_id && <span>· WO: {c.work_order_id}</span>}
                    {c.assigned_crew_id && <span>· Crew: <strong>{c.assigned_crew_id}</strong></span>}
                  </div>
                  {c.cause_assessment && (
                    <div className="mt-1 text-[11px] text-slate-500">Cause: {c.cause_assessment}</div>
                  )}
                </button>
              ))}
              {cases.length === 0 && (
                <div className="p-6 text-center text-xs text-slate-500">No cases found.</div>
              )}
            </div>
          </div>

          {/* Case Controls */}
          <div className="lg:col-span-6 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            {selected ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                  <div>
                    <div className="text-xs text-slate-500">
                      DMA {selected.dma_id} {selected.work_order_id ? `· Synced ${selected.work_order_id}` : ""}
                    </div>
                    <h3 className="text-base font-bold text-slate-900">{selected.case_id}</h3>
                  </div>
                  <CaseStatusBadge status={selected.status} />
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                    <div className="text-slate-500">Assigned Crew</div>
                    <div className="mt-0.5 font-bold text-slate-900">
                      {selected.assigned_crew_id || "Unassigned"}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                    <div className="text-slate-500">Human Approval</div>
                    <div className="mt-0.5 font-bold text-slate-900">
                      {selected.coordinator_approved ? "Coordinator Approved" : "Pending Review"}
                    </div>
                  </div>
                </div>

                {selected.coordinator_note && (
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                    <strong>Coordinator Note:</strong> {selected.coordinator_note}
                  </div>
                )}

                {/* Coordinator Actions */}
                <div className="space-y-3 border-t border-slate-200 pt-3">
                  <div className="text-xs font-bold text-slate-900">Coordinator Workflow Actions</div>

                  <input
                    type="text"
                    value={actionNote}
                    onChange={(e) => setActionNote(e.target.value)}
                    placeholder="Add review, dispatch, escalation, or closure note..."
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs focus:border-sky-600 focus:outline-none"
                  />

                  {/* Assign Crew */}
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={assignCrewId}
                      onChange={(e) => setAssignCrewId(e.target.value)}
                      className="flex-1 min-w-[180px] rounded-md border border-slate-300 px-3 py-2 text-xs bg-white"
                    >
                      {crews.map((cr) => (
                        <option key={cr.crew_id} value={cr.crew_id}>
                          {cr.crew_id} — {cr.name} ({cr.availability}, {cr.active_case_count}/{cr.max_active_cases})
                        </option>
                      ))}
                    </select>
                    <button
                      disabled={busy || !assignCrewId || selected.status === "closed"}
                      onClick={() =>
                        runAction(
                          () =>
                            apiFetch(`/api/v1/cases/${selected.case_id}/assign`, {
                              method: "POST",
                              body: JSON.stringify({
                                crew_id: assignCrewId,
                                note: actionNote || "Human-approved crew dispatch",
                              }),
                            }),
                          `Assigned ${assignCrewId} to ${selected.case_id}`
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-md bg-sky-700 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-50"
                    >
                      <UserCheck className="h-3.5 w-3.5" /> Assign Crew
                    </button>
                  </div>

                  {/* Lifecycle Buttons */}
                  <div className="flex flex-wrap gap-2">
                    {selected.status === "detected" && (
                      <button
                        disabled={busy}
                        onClick={() =>
                          runAction(
                            () =>
                              apiFetch(`/api/v1/cases/${selected.case_id}/review`, {
                                method: "POST",
                                body: JSON.stringify({ note: actionNote || "Coordinator reviewed evidence" }),
                              }),
                            `Marked ${selected.case_id} as reviewed`
                          )
                        }
                        className="inline-flex items-center gap-1.5 rounded border border-sky-300 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-800 hover:bg-sky-100"
                      >
                        <ClipboardCheck className="h-3.5 w-3.5" /> Mark Reviewed
                      </button>
                    )}

                    {selected.status !== "closed" && (
                      <>
                        <button
                          disabled={busy}
                          onClick={() =>
                            runAction(
                              () =>
                                apiFetch(`/api/v1/cases/${selected.case_id}/status`, {
                                  method: "POST",
                                  body: JSON.stringify({
                                    status: "escalated",
                                    note: actionNote || "Escalated for senior engineering review",
                                  }),
                                }),
                              `Escalated ${selected.case_id}`
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                        >
                          <ShieldAlert className="h-3.5 w-3.5" /> Escalate
                        </button>
                        <button
                          disabled={busy}
                          onClick={() =>
                            runAction(
                              () =>
                                apiFetch(`/api/v1/cases/${selected.case_id}/status`, {
                                  method: "POST",
                                  body: JSON.stringify({
                                    status: "closed",
                                    note: actionNote || "Verified and closed by coordinator",
                                  }),
                                }),
                              `Closed ${selected.case_id} (priority queue recalculated)`
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Close Case
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* Submitted Field Findings */}
                <div className="border-t border-slate-200 pt-3">
                  <div className="text-xs font-bold text-slate-900">
                    Field Findings ({selected.findings?.length || 0})
                  </div>
                  {selected.findings && selected.findings.length > 0 ? (
                    <div className="mt-2 space-y-2">
                      {selected.findings.map((f) => (
                        <div key={f.id} className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                          <div className="flex items-center justify-between font-semibold text-slate-800">
                            <span>{f.outcome.replace("_", " ")}</span>
                            <span className="text-slate-500">{f.crew_id}</span>
                          </div>
                          <p className="mt-1 text-slate-700">{f.notes}</p>
                          <div className="mt-1 text-[11px] text-slate-500">
                            By {f.submitted_by}
                            {f.pressure_bar_measured != null ? ` · Pressure: ${f.pressure_bar_measured} bar` : ""}
                            {f.estimated_loss_m3_day != null ? ` · Est. Loss: ${f.estimated_loss_m3_day} m³/day` : ""}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="mt-1.5 text-xs text-slate-500">
                      No field findings recorded yet. Assigned crew submits updates from the Field Investigation screen.
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="text-sm text-slate-500">Select a case to view controls.</div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
