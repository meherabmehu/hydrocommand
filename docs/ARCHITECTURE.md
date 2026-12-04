# HydroCommand — System Architecture

## 1. Architectural Overview (CPU-Only Modular Monolith)

HydroCommand is engineered as a **CPU-only, production-ready modular monolith** tailored for Dhaka municipal water utilities (DWASA-style DMA operations). Every layer is cleanly separated so individual intelligence modules can degrade independently without taking down control-room triage or field dispatch.

```text
+---------------------------------------------------------------------------------+
|                         OPERATORS & UTILITY STAFF                               |
|  Control Room Coordinator | Field Crew (Mobile) | NRW Analyst | System Admin    |
+---------------------------------------+-----------------------------------------+
                                        | HTTP/HTTPS (Port 3000)
                                        v
+---------------------------------------------------------------------------------+
|               FRONTEND — Next.js 14 (App Router) + Tailwind CSS                 |
|  14 Role-Scoped Pages · Leaflet + OSM (with Offline SVG Fallback) · Recharts    |
|  Relative API Proxy (/api/* -> BACKEND_INTERNAL_URL) · EN / বাংলা Toggle         |
+---------------------------------------+-----------------------------------------+
                                        | Internal Proxy (Port 8000)
                                        v
+---------------------------------------------------------------------------------+
|                  BACKEND — FastAPI + Pydantic + SQLAlchemy 2.0                  |
|  Auth & RBAC (PBKDF2-SHA256 + JWT) · Observability (/health, /ready, /metrics)  |
+------------------+--------------------+---------------------+-------------------+
| Data Ingestion   | 4 Intelligence     | Adaptive Fusion &   | Case Workflow &   |
| & Validation     | Modules (CPU-only) | Bilingual Explainer | Scenario Replay   |
|                  |                    |                     |                   |
| - JSON Schema    | 1. Temporal Loss   | - Priority vs Prob  | - Persistent Case |
|   Draft 2020-12  |    (LightGBM)      |   vs Confidence     |   State Machine   |
| - Quirks Norm.   | 2. Hydraulic Cause | - Conflict Detector | - Crew Capacity & |
| - Provenance &   |    (5-Class LGBM)  | - Per-DMA Degraded  |   Shift Checks    |
|   SHA-256 Audit  | 3. Multilingual    | - Role Outage       | - Scenario A-E +  |
| - Rejection Log  |    NLP (BN/EN)     |   Fallbacks         |   B+C Replay      |
|                  | 4. Impact & Crew   | - Grounded EN/BN    | - Audit Trail     |
|                  |    (SciPy Assign.) |   Operator Alerts   |                   |
+------------------+--------------------+---------------------+-------------------+
                                        |
                                        v
+---------------------------------------------------------------------------------+
|       PERSISTENT RELATIONAL DB (PostgreSQL 16 in Docker / SQLite WAL local)     |
|  19 ORM Tables · Alembic Migrations · Trained Model Artifacts (2.4 MB joblib)   |
+---------------------------------------------------------------------------------+
```

## 2. Role-Based Access Control (RBAC) Matrix

RBAC is strictly enforced on **every backend API endpoint** using JWT claims (`role`, `crew_id`), never merely hidden in the UI:

| Capability / Area | Control Room Coordinator | Field Crew | NRW Analyst | System Admin |
|---|---|---|---|---|
| Landing (`/`) & Sign In (`/signin`) | Yes | Yes | Yes | Yes |
| Dashboard, DMA Map, Priority Queue | Read | No | Read | Read |
| Create Case & Assign Crew (Human Approval) | **Yes** | No (`403`) | No (`403`) | **Yes** |
| View/Update Assigned Crew Cases & Submit Findings | All cases | **Own crew only** (others `403`) | Read-only (`403` write) | All cases |
| Water Loss Analytics & AI Explainability | Read | No | Read | Read |
| Citizen Report Audited Location Override | Yes | No (`403`) | **Yes** (audited) | Yes |
| System Health & Ingestion Overview | Read | No (`403`) | Read | **Full Control** |
| Fault Simulation / Read-Only Mode / CSV Upload | No (`403`) | No (`403`) | No (`403`) | **Yes** |
| Scenario Replay A–E / Baseline Reset | Yes | No (`403`) | No (`403`) | **Yes** |

## 3. Relational Database Design (19 Tables)

Managed via SQLAlchemy 2.0 ORM (`backend/app/db/models.py`) and Alembic (`backend/alembic/versions/54bd5cac6fbb_initial_schema.py`):
- **Core Infrastructure:** `dmas`, `critical_sites`, `sensor_feeds`, `crews`
- **Telemetry & Events:** `dma_metrics` (with `source_provenance`), `pressure_events`, `citizen_reports` (preserving immutable original text & hints alongside audited `resolved_dma_id`), `complaint_clusters`
- **Operations & Workflow:** `work_orders`, `cases`, `field_findings`, `priority_snapshots`
- **Governance, Auth & Replay:** `users`, `ingestion_runs`, `rejected_records`, `audit_events`, `scenario_replays`, `system_state`, `external_datasets`

## 4. Separation of Operational Concerns

1. **UTC Internals, Bangladesh Display Time:** All timestamps are normalized and persisted in UTC (`+00:00`) while operator displays reference Dhaka local context (`Asia/Dhaka`, UTC+06:00).
2. **Controllable Replay Clock:** Scenario replay advances or resets a persisted `replay_clock` without mutating or fabricating original measurement timestamps.
3. **Thread-Safe Queue Caching with Invalidation:** The fused 8-DMA priority queue is cached in memory for low-latency concurrent reads and immediately invalidated on any case mutation, report override, CSV ingestion, resilience toggle, or scenario replay.
