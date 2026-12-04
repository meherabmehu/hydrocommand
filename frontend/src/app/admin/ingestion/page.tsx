"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileCheck2,
  Play,
  RefreshCw,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, getStoredToken } from "@/lib/api";

export default function AdminIngestionPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [datasetType, setDatasetType] = useState("dma_metrics");
  const [file, setFile] = useState<File | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/admin/ingestion");
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runInvalidSample = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await apiFetch("/api/v1/admin/ingestion/run-invalid-sample", { method: "POST" });
      setFeedback({
        type: "ok",
        text: `Validated invalid_ingest.csv: ${res.accepted_rows} accepted, ${res.rejected_rows} rejected safely against official JSON Schema Draft 2020-12.`,
      });
      await load();
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Could not run invalid sample" });
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setFeedback(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch(
        `/api/v1/admin/ingestion/upload?dataset_type=${encodeURIComponent(datasetType)}`,
        { method: "POST", body: form }
      );
      setFile(null);
      setFeedback({
        type: "ok",
        text: `Uploaded ${res.source_file}: ${res.accepted_rows} accepted, ${res.rejected_rows} rejected (status: ${res.status}).`,
      });
      await load();
    } catch (err: any) {
      setFeedback({ type: "err", text: err?.detail || "Upload validation failed" });
    } finally {
      setBusy(false);
    }
  };

  const downloadRejectedCsv = async () => {
    const token = getStoredToken();
    const res = await fetch("/api/v1/admin/ingestion/rejected.csv", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const text = await res.text();
    const blob = new Blob([text], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "hydrocommand_rejected_records.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell
      title="Data Ingestion & Validation"
      subtitle="Official JSON Schema Draft 2020-12 validation, provenance tracking, and sanitized rejection logging"
      allowedRoles={["admin"]}
    >
      <div className="space-y-6">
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

        {/* Upload + Official Invalid Sample Test */}
        <div className="grid gap-5 lg:grid-cols-12">
          <form onSubmit={handleUpload} className="lg:col-span-7 rounded-lg border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Upload className="h-4 w-4 text-sky-700" /> Validate &amp; Ingest CSV File
            </div>
            <p className="text-xs text-slate-500">
              Every row is validated against official <code>Data_Pack/schemas/</code>. Invalid rows are rejected cleanly without crashing ingestion or leaking raw secrets.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={datasetType}
                onChange={(e) => setDatasetType(e.target.value)}
                className="rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
              >
                <option value="dma_metrics">dma_metrics (SCADA telemetry)</option>
                <option value="citizen_reports">citizen_reports (BN/EN complaints)</option>
                <option value="work_orders">work_orders (Field dispatch sync)</option>
              </select>
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="text-xs text-slate-700"
              />
              <button
                type="submit"
                disabled={busy || !file}
                className="rounded-md bg-sky-700 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-50"
              >
                Validate &amp; Ingest
              </button>
            </div>
          </form>

          <div className="lg:col-span-5 rounded-lg border border-slate-200 bg-white p-5 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <FileCheck2 className="h-4 w-4 text-amber-600" /> Official Rejection Verification
              </div>
              <p className="mt-1 text-xs text-slate-500">
                Run official <code>invalid_ingest.csv</code> (6 malformed rows: invalid DMA, negative flow, bad timestamp, out-of-range pressure) and download the sanitized report.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={runInvalidSample}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
              >
                <Play className="h-3.5 w-3.5" /> Test invalid_ingest.csv
              </button>
              <button
                onClick={downloadRejectedCsv}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Download Rejected CSV
              </button>
            </div>
          </div>
        </div>

        {/* Rejected Records Table */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-bold text-slate-900">
              Rejected Records ({data?.rejected_records?.length || 0})
            </h2>
            <button
              onClick={load}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2">Source File</th>
                  <th className="px-3 py-2">Row #</th>
                  <th className="px-3 py-2">Field</th>
                  <th className="px-3 py-2">Error Code</th>
                  <th className="px-3 py-2">Sanitized Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {(data?.rejected_records || []).slice(0, 30).map((r: any) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 font-mono">{r.source_file}</td>
                    <td className="px-3 py-2">{r.row_index}</td>
                    <td className="px-3 py-2 font-mono text-red-700">{r.field_name || "schema"}</td>
                    <td className="px-3 py-2 font-mono">{r.error_code}</td>
                    <td className="px-3 py-2 text-slate-700">{r.error_message}</td>
                  </tr>
                ))}
                {(!data?.rejected_records || data.rejected_records.length === 0) && (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                      No rejected rows logged yet. Click &ldquo;Test invalid_ingest.csv&rdquo; to inspect schema rejection.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Ingestion Run History */}
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
            Ingestion Audit &amp; Provenance Log ({data?.runs?.length || 0} recent runs)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2">Source File</th>
                  <th className="px-3 py-2">Dataset</th>
                  <th className="px-3 py-2">Provenance</th>
                  <th className="px-3 py-2">Accepted / Rejected</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">SHA-256 (prefix)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {(data?.runs || []).map((run: any) => (
                  <tr key={run.run_id}>
                    <td className="px-3 py-2 font-mono font-medium text-slate-900">{run.source_file}</td>
                    <td className="px-3 py-2">{run.dataset_type}</td>
                    <td className="px-3 py-2 capitalize">{run.provenance}</td>
                    <td className="px-3 py-2">
                      <span className="text-emerald-700 font-semibold">{run.accepted_rows}</span> /{" "}
                      <span className={run.rejected_rows > 0 ? "text-red-700 font-semibold" : "text-slate-500"}>
                        {run.rejected_rows}
                      </span>
                    </td>
                    <td className="px-3 py-2 capitalize">{run.status}</td>
                    <td className="px-3 py-2 font-mono text-slate-500">{(run.checksum_sha256 || "").slice(0, 12)}</td>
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
