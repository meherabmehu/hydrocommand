"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Droplets,
  MapPin,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function LandingPage() {
  const [summary, setSummary] = useState<any>(null);

  useEffect(() => {
    apiFetch("/api/v1/public/summary", {}, false)
      .then(setSummary)
      .catch(() => setSummary(null));
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Bar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-md bg-sky-700 text-white">
              <Droplets className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold text-slate-900">HydroCommand</div>
              <div className="text-xs text-slate-500">Municipal Water Loss & Leak Prioritization</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/signin"
              className="rounded-md bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800"
            >
              Sign In / Workspace
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:py-16">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-sky-800">
              <ShieldCheck className="h-3.5 w-3.5" /> Decision-Support Only · Human-in-the-Loop Dispatch
            </div>
            <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
              Prioritize urban water leaks with clear evidence, even when sensors are delayed or conflicting.
            </h1>
            <p className="mt-4 text-base leading-relaxed text-slate-600">
              HydroCommand combines District Metered Area (DMA) night flow telemetry, pressure and pump stress,
              bilingual Bangla/English citizen reports, and constrained crew capacity into a single operational workflow for Dhaka water utilities.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                href="/signin"
                className="inline-flex items-center gap-2 rounded-md bg-sky-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-sky-800"
              >
                Open Operator Workspace <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/signin#demo"
                className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Explore Role-Based Demo Access
              </Link>
            </div>
          </div>

          {/* Live Platform Snapshot */}
          <div className="mt-10 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs font-medium text-slate-500">Monitored DMAs</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {summary ? summary.dmas_monitored : "—"}
              </div>
              <div className="mt-1 text-xs text-slate-500">Official Dhaka zones</div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs font-medium text-slate-500">Critical Sites</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {summary ? summary.critical_sites_tracked : "—"}
              </div>
              <div className="mt-1 text-xs text-slate-500">Hospitals, schools, hubs</div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs font-medium text-slate-500">Field Crews</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {summary ? summary.field_crews_configured : "—"}
              </div>
              <div className="mt-1 text-xs text-slate-500">4 AI modules + Fusion</div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs font-medium text-slate-500">Operational Mode</div>
              <div className="mt-1 text-lg font-bold text-slate-900 uppercase">
                {summary ? summary.global_ingest_status : "Connecting..."}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {summary ? `Policy: ${summary.policy_version}` : "BDT (+06:00)"}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Four Roles */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <h2 className="text-lg font-bold text-slate-900">Four Role-Based Operational Workspaces</h2>
        <p className="mt-1 text-sm text-slate-600">
          Every role sees focused controls enforced by backend authorization — no clutter, no unauthorized overrides.
        </p>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <MapPin className="h-5 w-5 text-sky-700" />
            <h3 className="mt-3 text-sm font-bold text-slate-900">Control Room Coordinator</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
              Reviews ranked DMA priorities, inspects sensor vs report conflicts on the map, approves investigations, and dispatches available crews.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <Wrench className="h-5 w-5 text-teal-700" />
            <h3 className="mt-3 text-sm font-bold text-slate-900">Field Crew (Mobile)</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
              Sees only assigned tasks, acknowledges dispatch, records acoustic/pressure field findings, and updates repair status from mobile devices.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <Users className="h-5 w-5 text-sky-700" />
            <h3 className="mt-3 text-sm font-bold text-slate-900">NRW Analyst</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
              Separates real physical leaks from billing artifacts and demand surges, deduplicates multilingual reports, and audits model explanations.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <Activity className="h-5 w-5 text-slate-700" />
            <h3 className="mt-3 text-sm font-bold text-slate-900">System Admin</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
              Monitors live service health, validates data ingestion schemas, inspects rejected rows, replays scenarios A–E, and tests fault tolerance.
            </p>
          </div>
        </div>

        {/* Safety & Governance Box */}
        <div className="mt-8 rounded-lg border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">Safe Operational Guardrails</h3>
          <div className="mt-3 grid gap-3 sm:grid-cols-3 text-xs text-slate-600">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 mt-0.5" />
              <span>Never controls valves, cuts water supply, modifies customer bills, or dispatches crews automatically.</span>
            </div>
            <div className="flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 mt-0.5" />
              <span>Never labels commercial/billing anomalies as customer theft — flags them for billing/meter verification.</span>
            </div>
            <div className="flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 mt-0.5" />
              <span>Clearly flags stale/offline sensors, conflicting evidence, and synthetic vs official data provenance.</span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
