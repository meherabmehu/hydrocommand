# HydroCommand — Intelligent Water Loss & Leak Prioritization Platform

> **NSUCEC NeuraHack 2026 Final** · CPU-Only Modular Monolith for Municipal Water Loss Triage, Bilingual Citizen Report Intelligence, Explainable Multi-Signal Fusion, and Human-in-the-Loop Field Dispatch.

HydroCommand helps municipal water utility teams (modeled on Dhaka DMA operations) decide **where to inspect first**, **why**, **how confident the evidence is**, and **which field crew can safely respond** — even when SCADA telemetry is delayed, offline, or contradicts citizen reports.

---

## Visual Overview (Real Application Screenshots)

| Control Room Command Dashboard | Interactive Dhaka Map (OSM + Polygons) |
|---|---|
| ![Control Room Dashboard](docs/screenshots/03_coordinator_dashboard.png) | ![Interactive DMA Map](docs/screenshots/05_interactive_map.png) |

| Offline Coordinate Schematic Fallback | AI Fusion, OOD Stress-Test & Explainability |
|---|---|
| ![Offline Schematic Map](docs/screenshots/05b_offline_schematic_map.png) | ![AI Fusion & Models](docs/screenshots/11_ai_fusion_models.png) |

| Water Loss Analytics (Night Flow vs Apparent Loss) | System Health, Resilience & Scenario Replay |
|---|---|
| ![Water Loss Analytics](docs/screenshots/09_water_loss_analytics.png) | ![Scenario Replay & Load Evidence](docs/screenshots/14_scenario_replay.png) |

---

## Key Capabilities & Verified Audit Metrics

- **4 Real Trained CPU-Light Ensemble Intelligence Modules (`v2.0`, `7.5 MB` total) + Adaptive Fusion Policy (`fusion-policy-v1.2`):**
  1. **Temporal Water Loss (`temporal-ensemble-v2.0`: Calibrated LGBM + HistGB + ExtraTrees, 18 baseline-relative physics features):** In-Dist Synth PR-AUC `0.9981` (FAR `0.0001`, Brier `0.0010`, ECE `0.0014`), **Independent 6,000-row Hard OOD Stress-Test Macro F1 `0.8598` / Leak F1 `0.7446` / PR-AUC `0.8348` / FAR `2.67%` / ECE `0.0309`** (3.8× lower OOD FAR vs v1), unseen external **DS-07 Slovak WDN Leak F1 `0.8915` / PR-AUC `0.9260` / Macro F1 `0.5192`**, Official Dev Holdout Check **2/2 PASS**, plus runtime epistemic uncertainty (`ensemble_std`).
  2. **Hydraulic & Multi-Cause Classifier (`hydraulic-ensemble-v2.0`: Physics-Augmented LGBM + HistGB + ExtraTrees):** 5-class regime separation (Normal, Physical Leak, Billing Artifact, Heat Demand Surge, Combined Stress) with verified non-leaky baseline-relative features — In-Dist Macro F1 `0.9260`, **Hard OOD Stress-Test Macro F1 `0.7353`** (up from `0.4427` pre-audit; Unflagged Billing Artifact F1 `0.9818`).
  3. **Multilingual Citizen Report NLP (`nlp-multilingual-ensemble-v2.0`: Pure Distributional Word+Char TF-IDF + Calibrated LinearSVC + LogReg + SGD Ensemble):** Trained on **real Bangladeshi Bangla water grievances (`DS-06` BanglaPSG, 971 Water rows)** + deduplicated `DS-12` NYC DEP water complaints + curated Bangla/English/Banglish templates with verified **0 train/test string overlap, 0 official Data_Pack overlap, and 0 weak-label keyword leakage** — Group-Split Acc `0.7960` / Macro F1 `0.6689`, **60-pair Hard Duplicate Detection Benchmark F1 `0.9444` (Precision `0.9444`, Recall `0.9444`, FP Merge Rate `5.56%` — 3× lower via category/zone/content-aware scoring)**. Raw reports are never deleted.
  4. **Impact & Crew Prioritization (`impact-scipy-optimizer-v1.0`):** SciPy linear assignment over population, critical sites, crew availability, shift, zone, and capacity + deterministic fallback.
  5. **Adaptive Fusion & Grounded Bilingual Explainer:** Separates `operational_priority`, `issue_likelihood`, and `confidence`; flags conflicts; degrades cleanly per DMA; verified via automated **6-scenario Fusion Ablation Audit**; generates evidence-grounded English and Bangla (`বাংলা`) alerts.
- **9 / 28 External Datasets Downloaded & Integrated** (`DS-01`, `DS-02`, `DS-06` BanglaPSG, `DS-07` Slovak WDN, `DS-11`, `DS-12`, `DS-18`, `DS-20`, `DS-28`), plus unchanged official `Data_Pack` (29/29 SHA-256 verified).
- **14 Role-Scoped Pages across 4 Actors (Backend-Enforced JWT RBAC, Verified 84/84 Route × Viewport Audit):**
  - Audited in headless Playwright Chromium across all 14 routes × 6 viewports (`360/390/768/1024/1440/1920`) → **0 console errors, 0 page errors, 0 failed API calls, 0 horizontal overflows**.
  - Public: `/` (Landing), `/signin` (Standard Login + Clearly Separated Demo Workspaces)
  - Control Room Coordinator: `/coordinator/dashboard`, `/coordinator/map` (Leaflet OSM + Offline SVG Schematic), `/coordinator/queue`, `/coordinator/cases`
  - Field Crew (Mobile-First): `/crew/tasks`, `/crew/investigation`
  - NRW Analyst: `/analyst/analytics`, `/analyst/reports`, `/analyst/intelligence`
  - System Admin: `/admin/health`, `/admin/ingestion`, `/admin/scenarios`
- **All 6 Official Scenarios Verified Without Hardcoding:** `A` (Billing Artifact), `B` (Conflict), `C` (Stale/Offline), Combined `B+C`, `D` (Heat-Wave Demand + Leak), and `E` (Field Resolution Loop).
- **Resilience, Security, PostgreSQL Runtime & Sustained Load Performance:**
  - `/health`, `/api/health`, `/ready`, Prometheus `/metrics`, redacted structured JSON logging, CORS allowlist + `X-Content-Type-Options: nosniff`, CSV upload & formula-injection guards.
  - **14 / 14 pytest tests passing at 90% backend coverage** on SQLite WAL (`13/13` verified on PostgreSQL 17.12 prior to the final rulebook-gap test, `alembic upgrade head` verified cleanly).
  - **Sustained PostgreSQL 17.12 Load Test (`scripts/run_load_test.py`, 19,109 requests over 111.7s):**
    - `10u` (30s read): **245.9 req/s**, p95 `81.6 ms`, **0.0% errors**
    - `25u` (30s read): **210.4 req/s**, p95 `303.9 ms`, **0.0% errors**
    - `50u` (30s read): **155.2 req/s**, p95 `947.4 ms`, **0.04% errors**
    - `20u` (20s mixed read+write, 136 concurrent `POST /cases` writes): **32.4 req/s**, **0.0% errors** (`reports/load_test_results.json`)

---

## Quick Start

### Option A — Docker Compose (PostgreSQL 16 + FastAPI + Next.js)
```bash
cp .env.example .env
docker compose up --build -d
```
Open **http://localhost:3100** (Web App) or **http://localhost:8100/docs** (FastAPI OpenAPI).

### Option B — Local Run (Python 3.11+ & Node 20+)
```bash
# Backend
pip install -r backend/requirements.txt
cd backend && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8100

# Frontend (second terminal)
cd frontend && npm ci && npm run build && npm run start
```

### Run Automated Verification & CLI Scenario Replay
```bash
cd backend && pytest -v --cov=app                            # 14/14 E2E, RBAC, security, scenario & resilience tests
python3 scripts/replay_scenario.py --scenario B+C --reset-first  # CLI replay for A, B, C, D, E, or B+C
python3 scripts/replay_scenario.py --invalid-sample          # CLI validation of official invalid_ingest.csv
python3 scripts/run_load_test.py                             # Sustained 30s 10/25/50u + 20s mixed read/write load test
```

---

## Demo Workspace Credentials

| Role | Username | Password |
|---|---|---|
| Control Room Coordinator | `coordinator` | `demo-coordinator-2026` |
| Field Crew (`CREW-N1`) | `crew_night_1` | `demo-crew-2026` |
| Field Crew (`CREW-N2`, busy) | `crew_night_2` | `demo-crew2-2026` |
| NRW Analyst | `analyst` | `demo-analyst-2026` |
| System Admin | `admin` | `demo-admin-2026` |

---

## Documentation Suite

- [System Architecture & RBAC](docs/ARCHITECTURE.md)
- [Data Methodology, External Manifest & Provenance](docs/DATA_METHODOLOGY.md)
- [Model Training, OOD Stress-Test & Fusion Ablation Report](docs/MODEL_EVALUATION.md)
- [Responsible AI & Safe Operational Design](docs/RESPONSIBLE_DESIGN.md)
- [Official Scenario Verification (A–E & B+C)](docs/SCENARIO_VERIFICATION.md)
- [Resilience, Observability & Sustained Load-Test Report](docs/RESILIENCE_AND_LOAD_TEST.md)
- [Deployment & REST API Reference](docs/DEPLOYMENT_AND_API.md)
- [Rulebook Verification Guide](docs/RULEBOOK_VERIFICATION_GUIDE.md)
- [5-Minute Judge Live Demo Guide](docs/LIVE_DEMO_GUIDE.md)
- [Requirements Coverage & Status](docs/REQUIREMENTS_COVERAGE.md)
