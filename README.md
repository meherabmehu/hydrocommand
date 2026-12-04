# HydroCommand — Intelligent Water Loss & Leak Prioritization Platform

> **NSUCEC NeuraHack 2026 Final** · CPU-Only Modular Monolith for Municipal Water Loss Triage, Bilingual Citizen Report Intelligence, Explainable Multi-Signal Fusion, and Human-in-the-Loop Field Dispatch.

HydroCommand helps municipal water utility teams (modeled on Dhaka DMA operations) decide **where to inspect first**, **why**, **how confident the evidence is**, and **which field crew can safely respond** — even when SCADA telemetry is delayed, offline, or contradicts citizen reports.

---

## Key Capabilities

- **4 Real Trained CPU-Light Intelligence Modules + Adaptive Fusion Policy (`fusion-policy-v1.2`):**
  1. **Temporal Water Loss (`temporal-lgbm-v1.0`):** Causal rolling night-flow & residual anomaly detection (Synth Test PR-AUC `0.9973`, DS-07 External Unseen SCADA F1 `0.8829`, Official Holdout **2/2 PASS**).
  2. **Hydraulic & Multi-Cause Classifier (`hydraulic-multicause-lgbm-v1.0`):** 5-class regime separation distinguishing physical leaks from commercial billing artifacts and hot-weather demand surges (Synth Test Acc `0.9885`, Macro F1 `0.9464`).
  3. **Multilingual Citizen Report NLP (`nlp-multilingual-tfidf-v1.0`):** Bangla, English, and Banglish classification + duplicate clustering (Group-Split Acc `0.8893`, Duplicate Pairwise F1 `1.0`). Raw reports are never deleted.
  4. **Impact & Crew Prioritization (`impact-scipy-optimizer-v1.0`):** SciPy linear assignment over population, critical sites, crew availability, shift, zone, and capacity + deterministic fallback.
  5. **Adaptive Fusion & Grounded Bilingual Explainer:** Separates `operational_priority`, `leak_likelihood`, and `confidence`; flags conflicts; degrades cleanly per DMA; generates evidence-grounded English and Bangla (`বাংলা`) alerts.
- **14 Role-Scoped Pages across 4 Actors (Backend-Enforced JWT RBAC):**
  - Public: `/` (Landing), `/signin` (Standard Login + Clearly Separated Demo Workspaces)
  - Control Room Coordinator: `/coordinator/dashboard`, `/coordinator/map` (Leaflet OSM + Offline SVG Schematic), `/coordinator/queue`, `/coordinator/cases`
  - Field Crew (Mobile-First): `/crew/tasks`, `/crew/investigation`
  - NRW Analyst: `/analyst/analytics`, `/analyst/reports`, `/analyst/intelligence`
  - System Admin: `/admin/health`, `/admin/ingestion`, `/admin/scenarios`
- **All 6 Official Scenarios Verified Without Hardcoding:** `A` (Billing Artifact), `B` (Conflict), `C` (Stale/Offline), Combined `B+C`, `D` (Heat-Wave Demand + Leak), and `E` (Field Resolution Loop).
- **Resilience, Observability & Measured Load Performance:**
  - `/health`, `/ready`, Prometheus `/metrics`, redacted structured JSON logging
  - Individual module outage fallbacks & Read-Only Degraded Mode (`HTTP 503` on writes)
  - Real concurrency load test (`scripts/run_load_test.py`): **10 / 25 / 50 concurrent users → 0.0% errors, 187.7 req/s, p95 464.6 ms at 50 users** (`reports/load_test_results.json`)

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

### Run Automated Verification
```bash
pytest -v backend/tests/                  # 8/8 backend integration, RBAC, scenario & resilience tests
python3 scripts/run_load_test.py          # Real 10/25/50 concurrency load test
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
- [Model Training & Evaluation Report](docs/MODEL_EVALUATION.md)
- [Responsible AI & Safe Operational Design](docs/RESPONSIBLE_DESIGN.md)
- [Official Scenario Verification (A–E & B+C)](docs/SCENARIO_VERIFICATION.md)
- [Resilience, Observability & Load-Test Report](docs/RESILIENCE_AND_LOAD_TEST.md)
- [Deployment & REST API Reference](docs/DEPLOYMENT_AND_API.md)
- [5-Minute Judge Live Demo Guide](docs/LIVE_DEMO_GUIDE.md)
- [Requirements Coverage & Status](docs/REQUIREMENTS_COVERAGE.md)
