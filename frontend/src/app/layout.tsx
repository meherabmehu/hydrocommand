import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";

export const metadata: Metadata = {
  title: "HydroCommand — Intelligent Water Loss & Leak Prioritization Platform",
  description:
    "Decision-support platform for municipal water utilities: multi-signal leak triage, bilingual citizen report intelligence, explainable fusion, and field crew workflow.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
