# HydroCommand — Internal Requirements & Verification Checklist

Mapped directly against the official **NSUCEC NeuraHack 2026 Final Problem Statement** and judging rubric (Total = 100 marks).

| Rubric Dimension | Weight | Mandatory Requirement | Backend / Module | Frontend Route(s) | Verification |
|---|---:|---|---|---|---|
| **Intelligence & Fusion** | 25 | ≥3 distinct intelligence roles (+ 4th impact/crew optimizer) actively driving rank | `app/intelligence/temporal.py`, `hydraulic.py`, `nlp.py`, `impact_ranker.py` | `/coordinator/queue`, `/analyst/intelligence`, `/analyst/analytics`, `/analyst/reports` | Independent evaluation report + holdout test + pytest |
| **Intelligence & Fusion** | — | Dedicated fusion policy handling signal agreement & conflict, emitting confidence & `review_required` | `app/fusion/engine.py` | `/coordinator/queue`, `/analyst/intelligence` | Scenario B conflict test, Scenario C degraded test |
| **Intelligence & Fusion** | — | Grounded explanations + Bangla/EN/Banglish NLP + Bangla operational alert | `app/fusion/explainer.py`, `app/intelligence/nlp.py` | `/coordinator/queue`, `/analyst/reports` | Unit & scenario assertions |
| **Operator App & Case Workflow** | 20 | Working 14-page operator web application across 4 RBAC actors | `app/core/auth.py`, `app/api/` | All 14 routes (`/`, `/signin`, `/coordinator/*`, `/crew/*`, `/analyst/*`, `/admin/*`) | Playwright route & responsive check |
| **Operator App & Case Workflow** | — | Ranked queue with explicit ranking factors, evidence, conflicts, uncertainty | `GET /api/v1/queue`, `GET /api/v1/queue/{dma_id}` | `/coordinator/queue`, `/coordinator/map` | API & E2E tests |
| **Operator App & Case Workflow** | — | Case workflow (`detected -> reviewed -> assigned -> acknowledged -> in_progress -> escalated/resolved -> closed`) with ownership & immutable audit | `app/api/cases.py`, `app/services/case_service.py` | `/coordinator/cases`, `/crew/tasks`, `/crew/investigation` | End-to-end flow tests (≥2 flows) |
| **Data Ingest & Scenarios** | 15 | Ingest ≥2 source types, JSON-schema validation, pipe-flags & `"null"` normalization, FK check, reject & log `invalid_ingest.csv` | `app/ingestion/validator.py`, `loader.py` | `/admin/ingestion` | Automated schema & invalid_ingest tests |
| **Data Ingest & Scenarios** | — | Extended historical baseline (90 days/DMA, clearly labelled) + external datasets + synthetic training episodes | `scripts/download_external_data.py`, `scripts/generate_synthetic_data.py` | `/analyst/analytics`, `/admin/ingestion` | Provenance tags & zero-leakage tests |
| **Data Ingest & Scenarios** | — | Scenarios A, B, C, D, E + combined B+C replay without hardcoded outcomes | `app/scenarios/replay.py` | `/admin/scenarios` | Automated assertions for A, B, C, D, E, B+C |
| **Resilience & Safe Behavior** | 15 | Per-DMA degraded mode on stale/offline feeds, preserving original timestamps | `app/fusion/engine.py`, `app/scenarios/replay.py` | `/coordinator/queue`, `/coordinator/map`, `/admin/health` | Scenario C & B+C tests |
| **Resilience & Safe Behavior** | — | Fallback ranker & partial-role fusion when a model/role is down | `app/intelligence/impact_ranker.py`, `app/fusion/engine.py` | `/admin/health`, `/coordinator/queue` | Fault-injection pytest & live demo toggle |
| **Resilience & Safe Behavior** | — | Guardrails: human approval required, no auto-dispatch, no theft verdicts, safe wording | Backend RBAC + Explainer + UI | All operator pages | Automated wording & workflow checks |
| **Deploy, Observe & Load Test** | 15 | One-command `docker compose up --build` (Postgres + Backend + Frontend + Prometheus) | `docker-compose.yml`, Dockerfiles | `/admin/health` | Config verification & startup guide |
| **Deploy, Observe & Load Test** | — | `/health`, `/ready`, `/metrics` (Prometheus), structured JSON logs (no PII/secrets) | `app/core/observability.py` | `/admin/health` | Live endpoint verification |
| **Deploy, Observe & Load Test** | — | Load test on prioritization API at modest concurrency (10, 25, 50) with latency/error report | `scripts/load_test.py` | `/admin/scenarios` | `docs/LOAD_TEST_REPORT.md` |
| **Docs & Understanding** | 10 | Architecture, Data Methodology, Model Eval, Responsible Design, Scenarios, Resilience, Load Test, Demo Guide, Coverage Report | `README.md`, `docs/*.md` | — | Complete review |
