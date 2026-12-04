# HydroCommand — Resilience, Observability & Concurrency Load-Test Report

## 1. Resilience & Safe Failure Modes (Verified in `pytest`)

| Failure Mode | Trigger / Simulation | Observed Safe System Behavior |
|---|---|---|
| **Malformed Ingestion Data** | Official `samples/invalid_ingest.csv` (6 invalid rows) | 0 accepted, **6/6 rejected** against JSON Schema Draft 2020-12; sanitized error CSV downloadable at `/api/v1/admin/ingestion/rejected.csv`; database untouched. |
| **Stale / Offline Telemetry** | Official Scenario C (`DMA-GUL-014` stale, `DMA-MDP-007` offline) | Per-DMA degraded banner; confidence capped (`0.52` / `0.38`); original measurement timestamps preserved; healthy DMAs unaffected. |
| **Module 1 (Temporal) Outage** | Admin toggle `disabled_roles=["temporal"]` | Queue stays HTTP 200 across all 8 DMAs; `temporal_water_loss` flagged in `missing_roles`; fusion falls back to hydraulic + NLP + impact signals with capped confidence. |
| **Module 2 (Hydraulic) Outage** | Admin toggle `disabled_roles=["hydraulic"]` | `hydraulic_operational_stress` flagged in `missing_roles`; temporal + NLP remain active. |
| **Module 3 (NLP) Outage** | Admin toggle `disabled_roles=["nlp"]` | `citizen_report_nlp` flagged in `missing_roles`; SCADA-only triage continues with explicit uncertainty note. |
| **Module 4 (Impact/Crew) Outage** | Admin toggle `disabled_roles=["impact"]` | `impact_optimizer_fallback` activates deterministic fallback ranking without crashing dispatch views. |
| **Read-Only Degraded Mode** | Admin toggle `read_only_mode=true` | All read endpoints (`/dashboard`, `/queue`, `/map`, `/cases`) return HTTP 200; write mutations (`POST /cases`, uploads, overrides) safely return **HTTP 503** with plain-language message. |
| **Offline Map Tiles** | OpenStreetMap tile errors or toggle on `/coordinator/map` | Automatically switches to an interactive coordinate-accurate **Offline Schematic SVG** map showing official polygons, all 8 DMAs, and critical sites. |

---

## 2. Observability

- **Health Probe:** `GET /health` → `{"status": "ok", "service": "hydrocommand-api", ...}`
- **Readiness Probe:** `GET /ready` → verifies DB query (`SELECT 1`) and confirms 8 DMAs loaded (`{"status": "ready", "dmas_loaded": 8}`)
- **Prometheus Metrics:** `GET /metrics` exposes `hydrocommand_http_requests_total`, `hydrocommand_http_request_duration_seconds`, `hydrocommand_degraded_dmas`, `hydrocommand_fallback_activations_total`, `hydrocommand_ingest_rejected_total`, `hydrocommand_scenario_replays_total`
- **Structured JSON Logs:** Redacts phone numbers, bearer tokens, passwords, and secrets before writing to stdout.

---

## 3. Real Concurrency Load-Test Results (`reports/load_test_results.json`)

Executed with `scripts/run_load_test.py` (`httpx.AsyncClient`) directly against the live FastAPI `uvicorn` server on the CPU-only sandbox (**2 vCPU, 1.9 GiB RAM, SQLite WAL**), exercising a realistic mixed operator workload across 8 endpoints (`/health`, `/api/v1/dashboard`, `/api/v1/queue`, `/api/v1/map`, `/api/v1/cases`, `/api/v1/analytics/timeseries`, `/api/v1/reports`, `/api/v1/admin/health`):

| Concurrent Users | Total Requests | Wall Time (s) | Throughput (req/s) | p50 Latency (ms) | p95 Latency (ms) | p99 Latency (ms) | Max (ms) | Errors | Error Rate |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **10** | 80 | 0.466 | **171.82** | **48.80** | **108.66** | **128.69** | 133.54 | 0 | **0.0%** |
| **25** | 150 | 0.803 | **186.71** | **131.42** | **198.94** | **226.76** | 238.12 | 0 | **0.0%** |
| **50** | 250 | 1.332 | **187.74** | **250.83** | **464.61** | **606.10** | 647.57 | 0 | **0.0%** |

**Interpretation:** Under 50 simultaneous utility operators on a 2-vCPU single-worker instance, HydroCommand sustained **187.7 req/s with 0.0% errors** and **p95 under 465 ms**. In Docker Compose deployment (`--workers 2` + PostgreSQL 16 connection pooling), concurrency headroom scales further.
