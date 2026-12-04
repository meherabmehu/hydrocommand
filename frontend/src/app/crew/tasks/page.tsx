"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, ClipboardList, RefreshCw, Wrench } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CaseStatusBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CaseItem } from "@/lib/types";

export default function CrewTasksPage() {
  const { user, lang } = useAuth();
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/cases");
      setCases(res.cases || []);
    } catch (err: any) {
      setMsg(err?.detail || "Could not load assigned tasks");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const acknowledge = async (caseId: string) => {
    setBusyId(caseId);
    setMsg(null);
    try {
      await apiFetch(`/api/v1/cases/${caseId}/status`, {
        method: "POST",
        body: JSON.stringify({ status: "acknowledged", note: "Field crew acknowledged dispatch on mobile" }),
      });
      setMsg(`Task ${caseId} acknowledged.`);
      await load();
    } catch (err: any) {
      setMsg(err?.detail || "Could not acknowledge task");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AppShell
      title={lang === "bn" ? "নির্ধারিত মাঠ পর্যায়ের কাজ" : "Field Crew Assigned Tasks"}
      subtitle={
        user?.crew_id
          ? `Showing tasks scoped strictly to ${user.crew_id} (cannot access other crews' cases)`
          : "Field task overview"
      }
      allowedRoles={["field_crew", "coordinator", "admin"]}
    >
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-center justify-between">
          <div className="text-xs text-slate-600">
            Active &amp; Assigned Tasks: <strong>{cases.length}</strong>
          </div>
          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        </div>

        {msg && (
          <div className="rounded-md border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900">
            {msg}
          </div>
        )}

        {loading && cases.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
            Loading assigned tasks...
          </div>
        ) : cases.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
            <ClipboardList className="mx-auto h-8 w-8 text-slate-400" />
            <div className="mt-2 text-sm font-semibold text-slate-800">No tasks currently assigned</div>
            <p className="mt-1 text-xs text-slate-500">
              When the Control Room Coordinator assigns a case to {user?.crew_id || "your crew"}, it will appear here immediately.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {cases.map((c) => (
              <div key={c.case_id} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Wrench className="h-4 w-4 text-sky-700" />
                      <span className="text-sm font-bold text-slate-900">{c.case_id}</span>
                      <CaseStatusBadge status={c.status} />
                    </div>
                    <div className="mt-1 text-xs text-slate-600">
                      DMA: <strong>{c.dma_id}</strong> · Priority Score: <strong>{c.priority_score}</strong>
                      {c.assigned_crew_id && ` · Crew: ${c.assigned_crew_id}`}
                    </div>
                  </div>
                </div>

                {c.cause_assessment && (
                  <div className="mt-2 text-xs text-slate-700">
                    <strong>Preliminary Assessment:</strong> {c.cause_assessment}
                  </div>
                )}

                {c.coordinator_note && (
                  <div className="mt-2 rounded bg-slate-50 border border-slate-200 p-2.5 text-xs text-slate-700">
                    <strong>Coordinator Guidance:</strong> {c.coordinator_note}
                  </div>
                )}

                {c.evidence_snapshot?.alert_bn && (
                  <div className="mt-2 rounded bg-sky-50/70 border border-sky-200 p-2.5 text-xs text-slate-800">
                    <strong>বাংলা নির্দেশনা:</strong> {c.evidence_snapshot.alert_bn}
                  </div>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  {c.status === "assigned" && (
                    <button
                      onClick={() => acknowledge(c.case_id)}
                      disabled={busyId === c.case_id}
                      className="flex-1 min-w-[140px] inline-flex items-center justify-center gap-1.5 rounded-md border border-sky-600 bg-sky-50 px-3 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {busyId === c.case_id ? "Updating..." : "Acknowledge Task"}
                    </button>
                  )}
                  <Link
                    href={`/crew/investigation?case=${c.case_id}`}
                    className="flex-1 min-w-[160px] inline-flex items-center justify-center gap-1.5 rounded-md bg-sky-700 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-800"
                  >
                    Open Investigation <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
