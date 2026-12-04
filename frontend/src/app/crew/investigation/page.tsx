"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Play, Send } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CaseStatusBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";

function InvestigationInner() {
  const params = useSearchParams();
  const initialCase = params.get("case");

  const [cases, setCases] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string>(initialCase || "");
  const [leakFound, setLeakFound] = useState("yes");
  const [pressureObs, setPressureObs] = useState(true);
  const [visibleWater, setVisibleWater] = useState(true);
  const [needsMore, setNeedsMore] = useState(false);
  const [recommendedStatus, setRecommendedStatus] = useState("completed");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch("/api/v1/cases");
      const list = res.cases || [];
      setCases(list);
      if (!selectedId && list[0]) setSelectedId(list[0].case_id);
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Could not load assigned cases" });
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selected = cases.find((c) => c.case_id === selectedId) || cases[0] || null;

  const setInProgress = async () => {
    if (!selected) return;
    setBusy(true);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/cases/${selected.case_id}/transition`, {
        method: "POST",
        body: JSON.stringify({ target_status: "in_progress", notes: "Crew on site conducting acoustic & pressure test" }),
      });
      setFeedback({ type: "ok", text: `Case ${selected.case_id} marked In Progress.` });
      await load();
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Could not update status" });
    } finally {
      setBusy(false);
    }
  };

  const submitFinding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch(`/api/v1/cases/${selected.case_id}/findings`, {
        method: "POST",
        body: JSON.stringify({
          leak_found: leakFound,
          pressure_issue_observed: pressureObs,
          visible_water: visibleWater,
          additional_inspection_required: needsMore,
          recommended_status: recommendedStatus,
          notes: notes.trim(),
        }),
      });
      setNotes("");
      setFeedback({
        type: "ok",
        text: `Field findings saved for ${selected.case_id} — case status synced to '${res.case?.status}'.`,
      });
      await load();
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Could not submit findings" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell
      title="Field Investigation & Resolution"
      subtitle="Mobile-ready inspection log synced directly with Control Room case state"
      allowedRoles={["field_crew", "coordinator", "admin"]}
    >
      <div className="mx-auto max-w-3xl space-y-5">
        {feedback && (
          <div
            className={`flex items-center gap-2 rounded-md border px-4 py-2.5 text-xs ${
              feedback.type === "ok"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-red-200 bg-red-50 text-red-800"
            }`}
          >
            {feedback.type === "ok" ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
            <span>{feedback.text}</span>
          </div>
        )}

        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <label className="block text-xs font-semibold text-slate-700">Select Assigned Case</label>
          <select
            value={selected?.case_id || ""}
            onChange={(e) => setSelectedId(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            {cases.map((c) => (
              <option key={c.case_id} value={c.case_id}>
                {c.case_id} — {c.dma_id} ({c.status})
              </option>
            ))}
          </select>

          {selected && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3 text-xs">
              <div className="flex items-center gap-2">
                <CaseStatusBadge status={selected.status} />
                <span className="text-slate-600">
                  Crew: <strong>{selected.assigned_crew_id || "Unassigned"}</strong>
                </span>
              </div>
              {["assigned", "acknowledged"].includes(selected.status) && (
                <button
                  onClick={setInProgress}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                >
                  <Play className="h-3.5 w-3.5" /> Start On-Site Work
                </button>
              )}
            </div>
          )}
        </div>

        {selected ? (
          <form onSubmit={submitFinding} className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-bold text-slate-900">Record On-Site Inspection Findings</h2>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">Leak Confirmed?</label>
                <select
                  value={leakFound}
                  onChange={(e) => setLeakFound(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="yes">Yes — Confirmed Physical Leak</option>
                  <option value="suspected">Suspected — Acoustic Signal Only</option>
                  <option value="no">No — False Alarm / Billing / Normal</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Recommended Next Status</label>
                <select
                  value={recommendedStatus}
                  onChange={(e) => setRecommendedStatus(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="completed">Completed / Resolved on Site</option>
                  <option value="repair_needed">Repair Crew Needed</option>
                  <option value="further_investigation">Further Investigation Required</option>
                  <option value="escalate">Escalate to Senior Engineer</option>
                </select>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3 text-xs">
              <label className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 p-2.5 cursor-pointer">
                <input type="checkbox" checked={pressureObs} onChange={(e) => setPressureObs(e.target.checked)} />
                Pressure Drop Observed
              </label>
              <label className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 p-2.5 cursor-pointer">
                <input type="checkbox" checked={visibleWater} onChange={(e) => setVisibleWater(e.target.checked)} />
                Visible Surface Water
              </label>
              <label className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 p-2.5 cursor-pointer">
                <input type="checkbox" checked={needsMore} onChange={(e) => setNeedsMore(e.target.checked)} />
                Needs Follow-Up Check
              </label>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">Field Observations (English or বাংলা)</label>
              <textarea
                rows={3}
                required
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Describe acoustic readings, valve status, exact landmark, or repair performed..."
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={busy || selected.status === "closed"}
              className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-sky-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-sky-800 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              {busy ? "Submitting..." : "Submit Field Findings"}
            </button>
          </form>
        ) : (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
            No assigned cases available for investigation.
          </div>
        )}

        {selected && selected.findings && selected.findings.length > 0 && (
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Previous Logs for {selected.case_id}
            </h3>
            <div className="mt-2 space-y-2">
              {selected.findings.map((f: any) => (
                <div key={f.id} className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-semibold text-slate-800">
                    Leak: {f.leak_found} · Recommended: {f.recommended_status} · {f.crew_id}
                  </div>
                  <p className="mt-1 text-slate-700">{f.notes}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function CrewInvestigationPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-600">Loading investigation...</div>}>
      <InvestigationInner />
    </Suspense>
  );
}
