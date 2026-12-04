# HydroCommand — Resilience, Observability & Sustained PostgreSQL Load-Test Report

## 1. Resilience, Security & Safe Failure Modes (13/13 Pytest @ 91% Coverage on SQLite & PostgreSQL 17.12)

| Failure / Security Mode | Trigger / Verification | Observed Safe System Behavior |
|---|---|---|
| **Malformed Ingestion Data** | Official `samples/invalid_ingest.csv` (6 invalid rows) | 0 accepted, **6/6 rejected** against JSON Schema Draft 2020-12; CSV formula-sanitized export at `/api/v1/admin/ingestion/rejected.csv`; database untouched. |
| **Upload & Header Hardening** | Non-`.csv` upload, empty file, `>5 MB` limit, CORS & headers | Non-CSV/empty rejected (`400`), oversized rejected (`413`), explicit CORS origin allowlist, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`. |
| **Stale / Offline Telemetry** | Official Scenario C (`DMA-GUL-014` stale, `DMA-MDP-007` offline) | Per-DMA degraded banner; confidence capped (`0.52` / `0.38`); original measurement timestamps preserved; healthy DMAs unaffected. |
| **Individual Module Outages (Roles 1–4)** | Admin toggle `disabled_roles` (`temporal`, `hydraulic`, `nlp`, `impact`) | Queue stays HTTP 200 across all 8 DMAs; missing role explicitly tagged; fusion falls back safely with lowered confidence. |
| **Read-Only Degraded Mode** | Admin toggle `read_only_mode=true` | Read endpoints return HTTP 200; write mutations (`POST /cases`, uploads, overrides) safely return **HTTP 503**. |
| **Offline Map Tiles** | OpenStreetMap tile errors or toggle on `/coordinator/map` | Switches cleanly to interactive coordinate-accurate **Offline Schematic SVG** showing official GeoJSON polygons, all 8 DMAs, and 5 critical sites. |
| **PostgreSQL Concurrency Safety** | Sustained mixed read+write load test (2 workers, 20 concurrent users) | Read-cache rebuilds execute in memory under single-flight lock; persisted cluster writes use PostgreSQL `pg_advisory_xact_lock(942101)` — eliminating concurrent `UniqueViolation` races (`29.19% → 0.0%` errors). |

---

## 2. Observability & Database Runtime Verification

- **Database Migrations:** `alembic upgrade head` (`54bd5cac6fbb_initial_schema`) verified cleanly on **real PostgreSQL 17.12** AND SQLite WAL; all **13/13 pytest tests** pass identically on both database engines (`91%` statement coverage across `app/`).
- **Health & Readiness Probes:** `GET /health`, `GET /api/health`, and `GET /ready` (`SELECT 1` + 8 DMAs verified).
- **Prometheus Metrics:** `GET /metrics` exposes `hydrocommand_http_requests_total`, `hydrocommand_http_request_duration_seconds`, `hydrocommand_degraded_dmas`, `hydrocommand_fallback_activations_total`, `hydrocommand_ingest_rejected_total`, and `hydrocommand_scenario_replays_total`.
- **Structured JSON Logs:** Redacts phone numbers, bearer tokens, passwords, and secrets before writing to stdout.

---

## 3. Sustained PostgreSQL 17.12 Concurrency Load-Test Results (`reports/load_test_results.json`)

Executed with `scripts/run_load_test.py` (`httpx.AsyncClient`) against a live **FastAPI (`uvicorn --workers 2`) + PostgreSQL 17.12** stack on the CPU-only sandbox (**2 vCPU, 1.9 GiB RAM**), running **30-second sustained read stages** at `10`, `25`, and `50` concurrent users plus a **20-second sustained mixed read+write stage** (`20` concurrent users, 80% operational reads + 20% concurrent `POST /api/v1/cases` PostgreSQL writes = **19,109 total real HTTP requests over 111.7 seconds**):

| Stage | Concurrent Users | Wall Time (s) | Total Reqs | Writes | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | Errors | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Sustained Read (30s)** | **10** | 30.0 | **7,386** | 0 | **245.92** | **36.83** | **81.58** | 113.79 | 0 | **0.00%** |
| **Sustained Read (30s)** | **25** | 30.1 | **6,335** | 0 | **210.45** | **93.82** | **303.91** | 469.75 | 0 | **0.00%** |
| **Sustained Read (30s)** | **50** | 30.3 | **4,697** | 0 | **155.16** | **221.90** | **947.40** | 1,441.89 | 2 | **0.04%** |
| **Mixed Read+Write (20s)** | **20** | 21.3 | **691** | **136** | **32.42** | **427.04** | **2,426.73** | 4,407.92 | 0 | **0.00%** |

**Interpretation:** On a constrained 2-vCPU, 1.9 GiB RAM sandbox with PostgreSQL 17.12 running on the same host, HydroCommand sustained **245.9 req/s (p95 81.6 ms, 0% errors)** at 10 users, **210.4 req/s (p95 303.9 ms, 0% errors)** at 25 users, **155.2 req/s (0.04% errors)** at 50 users, and **136 concurrent PostgreSQL case writes with 0.00% errors** during mixed read+write traffic.
