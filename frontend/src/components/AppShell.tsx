"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Briefcase,
  Cpu,
  Database,
  Droplets,
  FileWarning,
  LayoutDashboard,
  ListOrdered,
  LogOut,
  Map as MapIcon,
  Menu,
  MessageSquareText,
  PlayCircle,
  ShieldCheck,
  Wrench,
  X,
} from "lucide-react";
import { ROLE_HOME, ROLE_LABELS, useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

interface NavItem {
  href: string;
  label: string;
  labelBn: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: Role[];
  group: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/coordinator/dashboard", label: "Command Dashboard", labelBn: "কমান্ড ড্যাশবোর্ড", icon: LayoutDashboard, roles: ["coordinator", "nrw_analyst", "admin"], group: "Control Room" },
  { href: "/coordinator/map", label: "Interactive DMA Map", labelBn: "ডিএমএ মানচিত্র", icon: MapIcon, roles: ["coordinator", "nrw_analyst", "admin"], group: "Control Room" },
  { href: "/coordinator/queue", label: "Priority Queue", labelBn: "অগ্রাধিকার তালিকা", icon: ListOrdered, roles: ["coordinator", "nrw_analyst", "admin"], group: "Control Room" },
  { href: "/coordinator/cases", label: "Cases & Crews", labelBn: "কেস ও ফিল্ড টিম", icon: Briefcase, roles: ["coordinator", "admin"], group: "Control Room" },

  { href: "/crew/tasks", label: "Assigned Tasks", labelBn: "নির্ধারিত কাজ", icon: Wrench, roles: ["field_crew", "coordinator", "admin"], group: "Field Operations" },
  { href: "/crew/investigation", label: "Field Investigation", labelBn: "মাঠ পর্যায়ে তদন্ত", icon: ShieldCheck, roles: ["field_crew", "coordinator", "admin"], group: "Field Operations" },

  { href: "/analyst/analytics", label: "Water Loss Analytics", labelBn: "পানি অপচয় বিশ্লেষণ", icon: BarChart3, roles: ["nrw_analyst", "coordinator", "admin"], group: "NRW Analytics" },
  { href: "/analyst/reports", label: "Citizen Reports", labelBn: "নাগরিক অভিযোগ", icon: MessageSquareText, roles: ["nrw_analyst", "coordinator", "admin"], group: "NRW Analytics" },
  { href: "/analyst/intelligence", label: "AI Fusion & Models", labelBn: "এআই বিশ্লেষণ ও ব্যাখ্যা", icon: Cpu, roles: ["nrw_analyst", "coordinator", "admin"], group: "NRW Analytics" },

  { href: "/admin/health", label: "System Health", labelBn: "সিস্টেম স্বাস্থ্য", icon: Activity, roles: ["admin"], group: "Administration" },
  { href: "/admin/ingestion", label: "Data Ingestion", labelBn: "ডেটা যাচাই ও লোড", icon: Database, roles: ["admin"], group: "Administration" },
  { href: "/admin/scenarios", label: "Scenario Replay", labelBn: "দৃশ্যপট রিপ্লে ও অডিট", icon: PlayCircle, roles: ["admin"], group: "Administration" },
];

export function AppShell({
  title,
  subtitle,
  allowedRoles,
  degradedBanner,
  children,
}: {
  title: string;
  subtitle?: string;
  allowedRoles?: Role[];
  degradedBanner?: string | null;
  children: React.ReactNode;
}) {
  const { user, loading, lang, setLang, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace(`/signin?next=${encodeURIComponent(pathname || "/")}`);
    }
  }, [loading, user, pathname, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Loading HydroCommand workspace...
      </div>
    );
  }

  const forbidden = allowedRoles && !allowedRoles.includes(user.role);
  const visibleNav = NAV_ITEMS.filter((n) => n.roles.includes(user.role));
  const grouped = visibleNav.reduce<Record<string, NavItem[]>>((acc, item) => {
    acc[item.group] = acc[item.group] || [];
    acc[item.group].push(item);
    return acc;
  }, {});

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col border-r border-slate-200 bg-white">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-sky-700 text-white">
            <Droplets className="h-5 w-5" />
          </div>
          <div>
            <Link href="/" className="text-sm font-bold tracking-tight text-slate-900">
              HydroCommand
            </Link>
            <div className="text-[11px] text-slate-500">Dhaka Water Loss Ops</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {Object.entries(grouped).map(([group, items]) => (
            <div key={group}>
              <div className="px-2.5 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {group}
              </div>
              <div className="space-y-0.5">
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors ${
                        active
                          ? "bg-sky-50 font-semibold text-sky-800 border border-sky-200"
                          : "text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span className="truncate">{lang === "bn" ? item.labelBn : item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-200 p-3.5 text-xs">
          <div className="font-semibold text-slate-800">{user.full_name}</div>
          <div className="text-slate-500 mt-0.5">
            {lang === "bn" ? ROLE_LABELS[user.role].bn : ROLE_LABELS[user.role].en}
          </div>
          {user.crew_id && (
            <div className="mt-1 inline-block rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
              {user.crew_id}
            </div>
          )}
          <div className="mt-3 flex items-center gap-2">
            <Link
              href="/signin"
              className="flex-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-center text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Switch Role
            </Link>
            <button
              onClick={() => {
                logout();
                router.push("/signin");
              }}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4">
              <div className="flex items-center gap-2 font-bold text-slate-900">
                <Droplets className="h-5 w-5 text-sky-700" /> HydroCommand
              </div>
              <button onClick={() => setMobileOpen(false)} className="p-1 text-slate-600">
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto p-3 space-y-4">
              {Object.entries(grouped).map(([group, items]) => (
                <div key={group}>
                  <div className="px-2 pb-1 text-[11px] font-semibold uppercase text-slate-400">{group}</div>
                  {items.map((item) => {
                    const Icon = item.icon;
                    const active = pathname === item.href;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        className={`flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm ${
                          active ? "bg-sky-50 font-semibold text-sky-800" : "text-slate-700"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                        <span>{lang === "bn" ? item.labelBn : item.label}</span>
                      </Link>
                    );
                  })}
                </div>
              ))}
            </nav>
            <div className="border-t border-slate-200 p-3 text-xs">
              <div className="font-semibold">{user.full_name}</div>
              <div className="text-slate-500">{ROLE_LABELS[user.role].en}</div>
              <div className="mt-2 flex gap-2">
                <Link
                  href="/signin"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 rounded border border-slate-300 px-2 py-1.5 text-center font-medium"
                >
                  Switch Role
                </Link>
                <button
                  onClick={() => {
                    logout();
                    router.push("/signin");
                  }}
                  className="rounded border border-slate-300 px-2.5 py-1.5"
                >
                  Sign Out
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Main Column */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-md border border-slate-200 p-1.5 text-slate-700 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-bold text-slate-900 sm:text-lg">{title}</h1>
              {subtitle && <p className="truncate text-xs text-slate-500">{subtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {user.is_demo && (
              <span className="hidden sm:inline-flex items-center rounded border border-sky-200 bg-sky-50 px-2 py-1 text-xs font-medium text-sky-800">
                Demo Workspace
              </span>
            )}
            <div className="inline-flex rounded-md border border-slate-300 bg-slate-50 p-0.5 text-xs">
              <button
                onClick={() => setLang("en")}
                className={`rounded px-2 py-1 font-medium ${
                  lang === "en" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                }`}
              >
                EN
              </button>
              <button
                onClick={() => setLang("bn")}
                className={`rounded px-2 py-1 font-medium ${
                  lang === "bn" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
                }`}
              >
                বাংলা
              </button>
            </div>
          </div>
        </header>

        {degradedBanner && (
          <div className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900 lg:px-6 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
            <span>{degradedBanner}</span>
          </div>
        )}

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          {forbidden ? (
            <div className="mx-auto max-w-lg rounded-lg border border-red-200 bg-white p-6 text-center shadow-sm">
              <FileWarning className="mx-auto h-10 w-10 text-red-600" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                Access Restricted for Your Role
              </h2>
              <p className="mt-1.5 text-sm text-slate-600">
                Your current role (<strong>{ROLE_LABELS[user.role].en}</strong>) does not have permission to view this page. Backend API endpoints also enforce this restriction.
              </p>
              <div className="mt-4 flex justify-center gap-3">
                <Link
                  href={ROLE_HOME[user.role]}
                  className="rounded-md bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800"
                >
                  Go to My Workspace
                </Link>
                <Link
                  href="/signin"
                  className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Switch Role
                </Link>
              </div>
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
