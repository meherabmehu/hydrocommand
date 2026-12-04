# HydroCommand — 5-Minute Live Judge Demo Guide

## Demo Accounts (Standard Login OR One-Click Demo Workspace on `/signin`)

| Role | Username | Password | Default Workspace |
|---|---|---|---|
| Control Room Coordinator | `coordinator` | `demo-coordinator-2026` | `/coordinator/dashboard` |
| Field Crew (`CREW-N1`) | `crew_night_1` | `demo-crew-2026` | `/crew/tasks` |
| Field Crew (`CREW-N2`, busy) | `crew_night_2` | `demo-crew2-2026` | `/crew/tasks` |
| NRW Analyst | `analyst` | `demo-analyst-2026` | `/analyst/analytics` |
| System Admin | `admin` | `demo-admin-2026` | `/admin/health` |

---

## Walkthrough Script

1. **Overview & Auth (`/` → `/signin`, 30s):**
   - Open `/` to see live operational counts and clear decision-support guardrails.
   - Click **Sign In / Workspace** → show standard JWT login alongside clearly separated Demo Workspace cards.

2. **Control Room Triage (`/coordinator/dashboard` → `/coordinator/map` → `/coordinator/queue` → `/coordinator/cases`, 90s):**
   - Toggle **EN / বাংলা** in the header and view grounded Bangla alerts on the dashboard.
   - Open **Interactive DMA Map**: hover official GeoJSON polygons (`DMA-GUL-014`, `DMA-MDP-007`) vs centroid markers; click **Offline Schematic View** to demonstrate offline map resilience.
   - Open **Priority Queue**: inspect how `operational_priority`, `leak_likelihood`, and `confidence` are separated, review contributing factors & alternatives, then open a case.
   - Open **Cases & Crews**: attempt to assign busy `CREW-N2` (rejected by backend capacity check), then assign available `CREW-N1`.

3. **Mobile Field Crew Workflow (`/crew/tasks` → `/crew/investigation`, 45s):**
   - Switch role to **Field Crew (CREW-N1)**: confirm only `CREW-N1` tasks appear (other crews' cases return `403`).
   - Acknowledge the task, start on-site work, and submit verified field findings (`leak_found=yes`, `recommended_status=completed`) → syncs directly to coordinator state.

4. **NRW Analyst Intelligence (`/analyst/analytics` → `/analyst/reports` → `/analyst/intelligence`, 60s):**
   - Switch to **NRW Analyst**: toggle **Generated 90-Day Synthetic Baseline** on/off to show clear provenance separation on dual-axis Recharts plots.
   - Open **Citizen Reports**: compare Raw vs Deduplicated Independent counts across Bangla/English/Banglish complaints; edit one report's DMA with an audited reason (original report text & hint preserved).
   - Open **AI Fusion & Models**: review all 4 trained models, DS-07 external validation, 2/2 official holdout check, and live per-DMA 4-role inspector.

5. **System Admin — Scenarios, Validation & Resilience (`/admin/scenarios` → `/admin/ingestion` → `/admin/health`, 75s):**
   - Switch to **System Admin**:
   - On `/admin/scenarios`: replay **Scenario A** (billing artifact on `DMA-JTR-002`), **Combined B+C** (conflict on `DMA-DHN-003` + stale/offline on `DMA-GUL-014`/`DMA-MDP-007`), **Scenario D** (heat-wave + leak), and **Scenario E** (`WO-8831` closed → `DMA-GUL-014` drops `#1 → #4`), showing live Before vs After diffs and real 10/25/50 load-test evidence.
   - On `/admin/ingestion`: click **Test invalid_ingest.csv** (6/6 rejected safely) and download the sanitized CSV report.
   - On `/admin/health`: toggle **Simulate Outage** on Role 1 (Temporal) or enable **Read-Only Degraded Mode**, verify graceful fallback, and open **Prometheus `/metrics`**.
