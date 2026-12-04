"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, clearAuthSession, getStoredToken, getStoredUser, saveAuthSession } from "./api";
import type { AuthUser, Role } from "./types";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  lang: "en" | "bn";
  setLang: (l: "en" | "bn") => void;
  login: (username: string, password: string) => Promise<AuthUser>;
  demoLogin: (role: Role) => Promise<AuthUser>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const ROLE_HOME: Record<Role, string> = {
  coordinator: "/coordinator/dashboard",
  field_crew: "/crew/tasks",
  nrw_analyst: "/analyst/analytics",
  admin: "/admin/health",
};

export const ROLE_LABELS: Record<Role, { en: string; bn: string }> = {
  coordinator: { en: "Control Room Coordinator", bn: "কন্ট্রোল রুম কোঅর্ডিনেটর" },
  field_crew: { en: "Field Crew", bn: "মাঠ পর্যায়ের টিম" },
  nrw_analyst: { en: "NRW Analyst", bn: "এনআরডব্লিউ বিশ্লেষক" },
  admin: { en: "System Admin", bn: "সিস্টেম অ্যাডমিন" },
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [lang, setLang] = useState<"en" | "bn">("en");

  useEffect(() => {
    const token = getStoredToken();
    const cached = getStoredUser();
    if (cached) setUser(cached);
    if (!token) {
      setLoading(false);
      return;
    }
    apiFetch<AuthUser>("/api/v1/auth/me")
      .then((u) => {
        setUser(u);
        saveAuthSession(token, u);
      })
      .catch(() => {
        clearAuthSession();
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (username: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: AuthUser }>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ identifier: username, password }) },
      false
    );
    saveAuthSession(res.access_token, res.user);
    setUser(res.user);
    return res.user;
  };

  const demoLogin = async (role: Role) => {
    const res = await apiFetch<{ access_token: string; user: AuthUser }>(
      `/api/v1/auth/demo/${role}`,
      { method: "POST" },
      false
    );
    saveAuthSession(res.access_token, res.user);
    setUser(res.user);
    return res.user;
  };

  const logout = () => {
    clearAuthSession();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, lang, setLang, login, demoLogin, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
