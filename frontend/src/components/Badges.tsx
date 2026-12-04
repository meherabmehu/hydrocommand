"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  ShieldAlert,
  Wifi,
  WifiOff,
} from "lucide-react";

export function SensorBadge({ status }: { status: string }) {
  const s = (status || "unknown").toLowerCase();
  if (s === "live") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
        <Wifi className="h-3 w-3" /> Live
      </span>
    );
  }
  if (s === "stale") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
        <Clock className="h-3 w-3" /> Delayed / Stale
      </span>
    );
  }
  if (s === "offline" || s === "missing") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
        <WifiOff className="h-3 w-3" /> {s === "offline" ? "Offline" : "No Data"}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
      <HelpCircle className="h-3 w-3" /> {status}
    </span>
  );
}

export function PriorityBadge({ level, score }: { level: string; score?: number }) {
  const l = (level || "low").toLowerCase();
  const scoreTxt = score !== undefined ? ` · ${score.toFixed(1)}` : "";
  if (l === "urgent") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-red-300 bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-800">
        <ShieldAlert className="h-3 w-3" /> Urgent{scoreTxt}
      </span>
    );
  }
  if (l === "high") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">
        <AlertTriangle className="h-3 w-3" /> High{scoreTxt}
      </span>
    );
  }
  if (l === "medium") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-sky-300 bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-800">
        Medium{scoreTxt}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
      Low{scoreTxt}
    </span>
  );
}

export function ConfidenceBadge({ level, value }: { level: string; value?: number }) {
  const pct = value !== undefined ? ` (${Math.round(value * 100)}%)` : "";
  if (level === "high") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
        <CheckCircle2 className="h-3 w-3" /> High Conf{pct}
      </span>
    );
  }
  if (level === "medium") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
        Medium Conf{pct}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
      Low Conf{pct}
    </span>
  );
}

export function CaseStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    detected: "border-slate-300 bg-slate-100 text-slate-700",
    reviewed: "border-sky-300 bg-sky-50 text-sky-800",
    assigned: "border-indigo-300 bg-indigo-50 text-indigo-800",
    acknowledged: "border-cyan-300 bg-cyan-50 text-cyan-800",
    in_progress: "border-amber-300 bg-amber-50 text-amber-800",
    escalated: "border-red-300 bg-red-50 text-red-800",
    resolved: "border-emerald-300 bg-emerald-50 text-emerald-800",
    closed: "border-slate-300 bg-slate-50 text-slate-600",
  };
  const cls = map[status] || "border-slate-200 bg-slate-50 text-slate-700";
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium capitalize ${cls}`}>
      {status.replace("_", " ")}
    </span>
  );
}
