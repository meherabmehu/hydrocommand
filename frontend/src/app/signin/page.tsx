"use client";

import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, Droplets, KeyRound, ShieldCheck, Users } from "lucide-react";
import { ROLE_HOME, useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

const DEMO_ROLES: Array<{
  role: Role;
  title: string;
  titleBn: string;
  username: string;
  desc: string;
}> = [
  {
    role: "coordinator",
    title: "Control Room Coordinator",
    titleBn: "কন্ট্রোল রুম কোঅর্ডিনেটর",
    username: "coordinator",
    desc: "Command dashboard, DMA map, priority queue, case approval & crew dispatch.",
  },
  {
    role: "field_crew",
    title: "Field Crew (CREW-N1)",
    titleBn: "ফিল্ড টিম (CREW-N1)",
    username: "crew_night_1",
    desc: "Mobile task queue for assigned cases only, field findings submission & resolution.",
  },
  {
    role: "nrw_analyst",
    title: "NRW Analyst",
    titleBn: "এনআরডব্লিউ বিশ্লেষক",
    username: "analyst",
    desc: "90-day water loss trends, bilingual report clusters & explainable AI audit (read-only on dispatch).",
  },
  {
    role: "admin",
    title: "System Admin",
    titleBn: "সিস্টেম অ্যাডমিন",
    username: "admin",
    desc: "Live health & metrics, ingestion schema validation, fault toggles & official scenario replay A–E.",
  },
];

function SignInInner() {
  const { login, demoLogin } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const nextUrl = params.get("next");

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = await login(username.trim(), password);
      router.push(nextUrl && nextUrl.startsWith("/") && nextUrl !== "/signin" ? nextUrl : ROLE_HOME[user.role]);
    } catch (err: any) {
      setError(err?.detail || err?.message || "Invalid credentials");
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async (role: Role) => {
    setError(null);
    setBusy(true);
    try {
      const user = await demoLogin(role);
      router.push(ROLE_HOME[user.role]);
    } catch (err: any) {
      setError(err?.detail || err?.message || "Could not start demo session");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 sm:px-6">
      <div className="mx-auto max-w-5xl">
        <div className="flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-md bg-sky-700 text-white">
              <Droplets className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold text-slate-900">HydroCommand</div>
              <div className="text-xs text-slate-500">Operator Sign In & Workspace Selection</div>
            </div>
          </Link>
          <Link href="/" className="text-xs font-medium text-sky-700 hover:underline">
            Back to Overview
          </Link>
        </div>

        {error && (
          <div className="mt-6 flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Standard Authenticated Sign In */}
          <div className="lg:col-span-5 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <KeyRound className="h-4 w-4 text-sky-700" /> Standard Operator Sign In
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Authenticates against backend JWT & role-based access control.
            </p>

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700">Username</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="e.g. coordinator, crew_night_1, analyst, admin"
                  required
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  required
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full rounded-md bg-sky-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
              >
                {busy ? "Signing in..." : "Sign In"}
              </button>
            </form>

            <div className="mt-5 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
              <div className="font-semibold text-slate-700">Seeded Operator Accounts</div>
              <ul className="mt-1.5 space-y-1 font-mono text-[11px]">
                <li>coordinator / demo-coordinator-2026</li>
                <li>crew_night_1 / demo-crew-2026 (CREW-N1)</li>
                <li>crew_night_2 / demo-crew2-2026 (CREW-N2)</li>
                <li>analyst / demo-analyst-2026</li>
                <li>admin / demo-admin-2026</li>
              </ul>
            </div>
          </div>

          {/* Clearly Separated Demo Workspace Access */}
          <div id="demo" className="lg:col-span-7 rounded-lg border border-sky-200 bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <Users className="h-4 w-4 text-sky-700" /> Demo Workspace Selection
              </div>
              <span className="rounded border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-800">
                Evaluated Role Access
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Clearly separated from standard credentials. Selecting a role issues a real role-scoped JWT token with backend RBAC enforced.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {DEMO_ROLES.map((item) => (
                <button
                  key={item.role}
                  type="button"
                  disabled={busy}
                  onClick={() => handleDemo(item.role)}
                  className="flex flex-col items-start rounded-lg border border-slate-200 bg-slate-50 p-4 text-left transition-colors hover:border-sky-500 hover:bg-sky-50/50 disabled:opacity-60"
                >
                  <div className="text-sm font-bold text-slate-900">{item.title}</div>
                  <div className="text-xs text-sky-800 mt-0.5">{item.titleBn}</div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-600">{item.desc}</p>
                  <div className="mt-3 text-xs font-semibold text-sky-700">
                    Enter Workspace →
                  </div>
                </button>
              ))}
            </div>

            <div className="mt-4 flex items-center gap-2 text-xs text-slate-500">
              <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
              <span>
                RBAC is strictly enforced on the API: Field Crew cannot edit another crew&apos;s case; NRW Analysts cannot dispatch crews or modify admin settings.
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function SignInPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-600">Loading sign in...</div>}>
      <SignInInner />
    </Suspense>
  );
}
