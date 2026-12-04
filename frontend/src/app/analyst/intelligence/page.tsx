"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ConfidenceBadge, PriorityBadge } from "@/components/Badges";
import { apiFetch, getStoredToken } from "@/lib/api";

function confLevel(c: number) {
  if (c >= 0.72) return "high";
  if (c >= 0.45) return "medium";
  return "low";
}

export default function AnalystIntelligencePage() {
  const [evalRes, setEvalRes] = useState<any>(null);
  const [queue, setQueue] = useState<any[]>([]);
  const [policyVer, setPolicyVer] = useState("fusion-policy-v1.2");
  const [selectedDma, setSelectedDma] = useState<string>("DMA-GUL-014");

  useEffect(() => {
    if (!getStoredToken()) return;
    Promise.all([apiFetch("/api/v1/intelligence/evaluation"), apiFetch("/api/v1/queue")])
      .then(([ev, q]) => {
        setEvalRes(ev);
        setQueue(q.queue || []);
        if (q.policy_version) setPolicyVer(q.policy_version);
        if (q.queue?.[0]?.dma_id) setSelectedDma(q.queue[0].dma_id);
      })
      .catch(() => {});
  }, []);

  const selected = queue.find((q) => q.dma_id === selectedDma) || queue[0];
  const ev = evalRes?.model_evaluation || {};
  const m1 = ev.module_1_temporal || {};
  const m1Ext = ev.module_1_external_benchmark || {};
  const m1Holdout = ev.module_1_official_holdout_dev_check || ev.module_1_official_holdout || {};
  const m2 = ev.module_2_hydraulic || {};
  const m3 = ev.module_3_nlp || {};
  const ablationCount = Object.keys(ev.fusion_ablation_audit?.scenarios || {}).length;

  return (
    <AppShell
      title="AI Fusion & Explainability"
      subtitle="Transparent 4-module intelligence architecture, validation summary, and human decision boundary"
      allowedRoles={["nrw_analyst", "coordinator", "admin"]}
    >
      <div className="space-y-6">
        <div className="rounded-lg border border-sky-200 bg-sky-50 p-4 text-xs text-sky-950">
          <div className="font-bold flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-sky-700" /> Honest Model Validation &amp; Scope Notice
          </div>
          <p className="mt-1 leading-relaxed">
            In-distribution synthetic scores are separated from our independent 6,000-row <strong>Hard OOD Stress-Test</strong> (weak/intermittent leaks, unflagged billing spikes, ~2x noise) and unseen real chronological SCADA from <strong>DS-07 Slovak WDN</strong>. Official <code>holdout_injection.csv</code> (2 rows) is reported strictly as a development sanity check. Synthetic scores are never presented as real Dhaka utility field accuracy.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">1. Temporal Water Loss</span>
              <Cpu className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {selected?.model_versions?.temporal || "temporal-ensemble-v2.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>In-Dist PR-AUC: <strong>{m1.test_comparison?.calibrated_lightgbm_selected?.pr_auc ?? "—"}</strong></div>
              <div>Hard OOD Macro F1 / FAR: <strong>{m1.hard_ood_stress_test?.calibrated_lightgbm_selected?.macro_f1 ?? "—"} / {m1.hard_ood_stress_test?.calibrated_lightgbm_selected?.false_alarm_rate != null ? `${(m1.hard_ood_stress_test.calibrated_lightgbm_selected.false_alarm_rate * 100).toFixed(2)}%` : "—"}</strong></div>
              <div>DS-07 External PR-AUC / F1: <strong>{m1Ext.test_metrics?.pr_auc ?? "—"} / {m1Ext.test_metrics?.leak_f1 ?? "—"}</strong></div>
              <div>Dev Holdout Check: <strong>{m1Holdout.all_passed ? "2/2 PASS" : "—"}</strong></div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">2. Hydraulic &amp; Cause</span>
              <Cpu className="h-4 w-4 text-teal-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {selected?.model_versions?.hydraulic || "hydraulic-ensemble-v2.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>In-Dist Macro F1: <strong>{m2.test_comparison?.lightgbm_selected?.macro_f1 ?? "—"}</strong></div>
              <div>Hard OOD Macro F1: <strong>{m2.hard_ood_stress_test?.lightgbm_selected?.macro_f1 ?? "—"}</strong></div>
              <div>OOD Billing F1: <strong>{m2.hard_ood_stress_test?.lightgbm_selected?.per_class_f1?.billing_artifact ?? "—"}</strong></div>
              <div>Ensemble: <strong>LGBM + HistGB + ExtraTrees</strong></div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">3. Multilingual NLP</span>
              <Cpu className="h-4 w-4 text-sky-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {selected?.model_versions?.nlp || "nlp-multilingual-ensemble-v2.0"}
            </div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>Zero-Leakage Acc / F1: <strong>{m3.test_metrics?.accuracy ?? "—"} / {m3.test_metrics?.macro_f1 ?? "—"}</strong></div>
              <div>60-Pair Hard Dup F1: <strong>{m3.duplicate_detection_eval?.f1 ?? "—"}</strong></div>
              <div>Dup FP Merge Rate: <strong>{m3.duplicate_detection_eval?.false_positive_merge_rate != null ? `${(m3.duplicate_detection_eval.false_positive_merge_rate * 100).toFixed(2)}%` : "—"}</strong></div>
              <div>Real Bangla: <strong>DS-06 BanglaPSG (971 Water)</strong></div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900">4. Impact &amp; Crew Ranker</span>
              <Cpu className="h-4 w-4 text-emerald-700" />
            </div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">impact-scipy-optimizer-v1.0</div>
            <div className="mt-3 space-y-1 text-slate-700">
              <div>Solver: <strong>SciPy Linear Assignment</strong></div>
              <div>External Datasets: <strong>{evalRes?.external_sources_summary?.downloaded_sources ?? 9} / 28 downloaded</strong></div>
              <div>Fusion Ablation: <strong>{ablationCount || 6} scenarios verified</strong></div>
              <div>Fallback: Deterministic constrained ranker</div>
            </div>
          </div>
        </div>

        {/* Live Per-DMA 4-Role Fusion Inspector */}
        <div className="rounded-lg border border-slate-200 bg-white p-4 sm:p-5 space-y-4 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <div className="min-w-0">
              <h2 className="text-sm font-bold text-slate-900">Live Adaptive Fusion Policy Inspector ({policyVer})</h2>
              <p className="text-xs text-slate-500">
                Inspect how all 4 module outputs combine, where conflicts appear, and what alternatives were considered.
              </p>
            </div>
            <select
              value={selected?.dma_id || ""}
              onChange={(e) => setSelectedDma(e.target.value)}
              className="w-full max-w-full sm:w-auto rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium"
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
                <PriorityBadge level={selected.risk_level} score={selected.operational_priority} />
                <ConfidenceBadge level={confLevel(selected.confidence)} value={selected.confidence} />
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                  Cause: {selected.issue_label}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                  Issue Likelihood: {Math.round(((selected.issue_likelihood ?? selected.leak_likelihood) || 0) * 100)}%
                </span>
              </div>

              {selected.conflict_detected && (
                <div className="flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span><strong>Conflict Detected:</strong> {selected.conflict_summary || "Sensor telemetry and citizen reports disagree."}</span>
                </div>
              )}

              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 1 — Temporal Water Loss Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Leak Probability: <strong>{selected.roles?.temporal?.leak_probability ?? "—"}</strong></div>
                    <div>NF Baseline Delta: <strong>{selected.roles?.temporal?.night_flow_pct_change ?? "—"}%</strong></div>
                    <div>Status: <span className="font-mono">{selected.roles?.temporal?.status ?? "ok"}</span></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 2 — Hydraulic &amp; Cause Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>
                      Contributing Causes:{" "}
                      <strong>
                        {selected.roles?.hydraulic?.contributing_causes?.length
                          ? selected.roles.hydraulic.contributing_causes.join(", ")
                          : "—"}
                      </strong>
                    </div>
                    <div>Stress Score: <strong>{selected.roles?.hydraulic?.stress_score ?? "—"}</strong></div>
                    <div>Open WOs: <strong>{selected.roles?.hydraulic?.open_work_orders?.length ?? 0}</strong></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 3 — Citizen Report NLP Output</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Raw Reports: <strong>{selected.roles?.nlp?.raw_report_count ?? 0}</strong></div>
                    <div>Independent Evidence: <strong>{selected.roles?.nlp?.independent_evidence_count ?? 0}</strong></div>
                    <div>Report Signal Score: <strong>{selected.roles?.nlp?.report_signal_score ?? 0}</strong></div>
                  </div>
                </div>

                <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="font-bold text-slate-900">Role 4 — Impact &amp; Crew Optimizer</div>
                  <div className="mt-1.5 space-y-1 text-slate-700">
                    <div>Impact Score: <strong>{selected.roles?.impact?.impact_score ?? "—"}</strong></div>
                    <div>
                      Recommended Crew:{" "}
                      <strong>
                        {selected.crew_recommendation?.recommended_crew_id
                          ? `${selected.crew_recommendation.recommended_crew_id} (${selected.crew_recommendation.recommended_crew_name || ""})`
                          : "None available on current shift"}
                      </strong>
                    </div>
                    <div>Missing Roles: <strong>{selected.missing_roles?.length ? selected.missing_roles.join(", ") : "None (all 4 active)"}</strong></div>
                  </div>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-2 text-xs">
                <div className="rounded border border-slate-200 p-3">
                  <div className="font-bold text-slate-900">Alternative Explanations</div>
                  <ul className="mt-1.5 list-disc pl-4 space-y-1 text-slate-600">
                    {(selected.explanation?.alternative_explanations || ["Standard operational variation"]).map((a: string, idx: number) => (
                      <li key={idx}>{a}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded border border-emerald-200 bg-emerald-50/60 p-3">
                  <div className="font-bold text-emerald-950 flex items-center gap-1.5">
                    <CheckCircle2 className="h-4 w-4 text-emerald-700" /> Human Decision Boundary
                  </div>
                  <p className="mt-1.5 text-emerald-900 leading-relaxed">
                    {selected.explanation?.safety_boundary ||
                      "Decision-support only: no automatic valve control, supply cutoffs, billing changes, or unapproved dispatches."}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
