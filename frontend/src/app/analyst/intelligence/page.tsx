"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge } from "@/components/Badges";
import { apiFetch } from "@/lib/api";
import type { QueueItem } from "@/lib/types";

export default function AnalystIntelligencePage() {
  const [evalData, setEvalData] = useState<any>(null);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [selectedDma, setSelectedDma] = useState<string>("DMA-GUL-014");

  useEffect(() => {
    Promise.all([apiFetch("/api/v1/intelligence/evaluation"), apiFetch("/api/v1/queue")]).then(
      ([ev, q]) => {
        setEvalData(ev);
        setQueue(q.queue || []);
        if (q.queue?.[0]?.dma_id) setSelectedDma(q.queue[0].dma_id);
      }
    );
  }, []);

  const selected = queue.find((q) => q.dma_id === selectedDma) || queue[0];
  const m1 = evalData?.module_1_temporal;
  const m2 = evalData?.module_2_hydraulic;
  const m3 = evalData?.module_3_nlp;
  const m4 = evalData?.module_4_impact_optimizer;

  return (
    <AppShell
      title="AI Fusion & Explainability"
      subtitle="Transparent 4-module intelligence architecture, validation summary, and human decision boundary"
      allowedRoles={["nrw_analyst", "coordinator", "admin"]}
    >
      <div className="space-y-6">
        {/* Honest Validation Disclaimer */}
        <div className="rounded-lg border border-sky-200 bg-sky-50 p-4 text-xs text-sky-950">
          <div className="font-bold flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-sky-700" /> Honest Model Validation &amp; Scope Notice
          </div>
          <p className="mt-1 leading-relaxed">
            Synthetic test metrics validate controlled episode generalization; external benchmark metrics use unseen chronological SCADA data from the Slovak Multisource WDN dataset (DS-07); official holdout checks test the 2 rows in <code>holdout_injection.csv</code>. Synthetic scores are never presented as real Dhaka utility field accuracy.
          </p>
        </div>

        {/* Four Trained Modules Summary */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">1. Temporal Water Loss</span>
              <Cpu className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {m1?.model_version || "temporal-lgbm-v1.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>Synth Test PR-AUC: <strong>{m1?.synthetic_test?.pr_auc ?? "—"}</strong></div>
              <div>Synth Macro F1: <strong>{m1?.synthetic_test?.macro_f1 ?? "—"}</strong></div>
              <div>DS-07 External F1: <strong>{m1?.external_ds07_validation?.leak_f1 ?? "—"}</strong></div>
              <div>Official Holdout: <strong>{m1?.official_holdout_check ? `${m1.official_holdout_check.passed}/${m1.official_holdout_check.total} PASS` : "—"}</strong></div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">2. Hydraulic &amp; Cause</span>
              <Cpu className="h-4 w-4 text-teal-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {m2?.model_version || "hydraulic-multicause-lgbm-v1.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>5-Class Accuracy: <strong>{m2?.synthetic_test?.accuracy ?? "—"}</strong></div>
              <div>Macro F1: <strong>{m2?.synthetic_test?.macro_f1 ?? "—"}</strong></div>
              <div>Classes: Normal, Leak, Billing, Demand, Combined</div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">3. Multilingual NLP</span>
              <Cpu className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {m3?.model_version || "nlp-multilingual-tfidf-v1.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>Group-Split Acc: <strong>{m3?.classification_test?.accuracy ?? "—"}</strong></div>
              <div>Macro F1: <strong>{m3?.classification_test?.macro_f1 ?? "—"}</strong></div>
              <div>Duplicate Pair F1: <strong>{m3?.duplicate_detection_test?.f1 ?? "—"}</strong></div>
              <div>Languages: Bangla, English, Banglish</div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">4. Impact &amp; Crew Ranker</span>
              <Cpu className="h-4 w-4 text-emerald-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {m4?.model_version || "impact-scipy-optimizer-v1.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>Solver: <strong>SciPy Linear Assignment</strong></div>
              <div>Constraints: Availability, Capacity, Zone, Skills</div>
              <div>Fallback: Deterministic greedy ranker</div>
            </div>
          </div>
        </div>

        {/* Interactive Per-DMA 4-Role Fusion Inspector */}
        <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                Live Adaptive Fusion Policy Inspector ({selected?.policy_version || "fusion-policy-v1.2"})
              </h2>
              <p className="text-xs text-slate-500">
                Inspect how all 4 module outputs combine, where conflicts appear, and what alternatives were considered.
              </p>
            </div>
            <select
              value={selected?.dma_id || ""}
              onChange={(e) => setSelectedDma(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium"
            >
              {queue.map((q) => (
                <option key={q.dma_id} value={q.dma_id}>
                  #{q.rank} {q.dma_id} — {q.dma_name}
                </option>
              ))}
            </select>
          </div>

          {selected && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <PriorityBadge level={selected.priority_level} score={selected.priority_score} />
                <ConfidenceBadge level={selected.confidence_level} value={selected.confidence} />
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                  Cause: {selected.cause_label}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                  Leak Likelihood: {Math.round(selected.leak_likelihood * 100)}%
                </span>
              </div>

              {selected.conflict_detected && (
                <div className="flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span><strong>Conflict Detected:</strong> {selected.conflict_summary}</span>
                </div>
              )}

              {/* 4-Module Signal Grid */}
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 1 — Temporal Water Loss Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Leak Probability: <strong>{selected.module_signals?.temporal?.leak_probability ?? "—"}</strong></div>
                    <div>Anomaly Score: <strong>{selected.module_signals?.temporal?.anomaly_score ?? "—"}</strong></div>
                    <div>NF Baseline Delta: <strong>{selected.module_signals?.temporal?.nf_delta_pct ?? "—"}%</strong></div>
                    <div>Model: <span className="font-mono">{selected.module_signals?.temporal?.model_used ?? "—"}</span></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 2 — Hydraulic &amp; Cause Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Predicted Cause: <strong>{selected.module_signals?.hydraulic?.predicted_cause ?? "—"}</strong></div>
                    <div>Stress Score: <strong>{selected.module_signals?.hydraulic?.hydraulic_stress_score ?? "—"}</strong></div>
                    <div>Billing Artifact Flag: <strong>{String(selected.module_signals?.hydraulic?.billing_artifact_flag ?? false)}</strong></div>
                    <div>Model: <span className="font-mono">{selected.module_signals?.hydraulic?.model_used ?? "—"}</span></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 3 — Citizen Report NLP Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Raw Reports: <strong>{selected.module_signals?.nlp?.raw_report_count ?? 0}</strong></div>
                    <div>Independent Clusters: <strong>{selected.module_signals?.nlp?.independent_report_count ?? 0}</strong></div>
                    <div>Independent Leak Reports: <strong>{selected.module_signals?.nlp?.independent_leak_count ?? 0}</strong></div>
                    <div>Evidence Score: <strong>{selected.module_signals?.nlp?.report_evidence_score ?? 0}</strong></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 4 — Impact &amp; Crew Optimizer</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Impact Score: <strong>{selected.module_signals?.impact?.impact_score ?? "—"}</strong></div>
                    <div>Recommended Crew: <strong>{selected.recommended_crew?.crew_id || "None available"}</strong></div>
                    <div>Human Review Required: <strong>{selected.review_required ? "Yes" : "Standard Approval"}</strong></div>
                    <div>Missing Roles: <strong>{selected.missing_roles?.length ? selected.missing_roles.join(", ") : "None (all active)"}</strong></div>
                  </div>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-2 text-xs">
                <div className="rounded border border-slate-200 p-3">
                  <div className="font-bold text-slate-900">Alternative Explanations</div>
                  <ul className="mt-1.5 list-disc pl-4 space-y-1 text-slate-600">
                    {selected.alternative_explanations.map((a, idx) => (
                      <li key={idx}>{a}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded border border-emerald-200 bg-emerald-50/60 p-3">
                  <div className="font-bold text-emerald-950 flex items-center gap-1.5">
                    <CheckCircle2 className="h-4 w-4 text-emerald-700" /> Human Decision Boundary
                  </div>
                  <p className="mt-1.5 text-emerald-900 leading-relaxed">{selected.safety_boundary_note}</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
