# HydroCommand — Deployment & REST API Reference

## 1. Docker Compose Deployment (Recommended — PostgreSQL 16 + FastAPI + Next.js)

```bash
cp .env.example .env
docker compose up --build -d
```

- **Frontend Web App:** `http://localhost:3100`
- **FastAPI Backend & OpenAPI Docs:** `http://localhost:8100` · `http://localhost:8100/docs`
- **Health / Readiness / Prometheus:** `/health`, `/ready`, `/metrics`
- On startup, `backend` automatically runs `alembic upgrade head` against PostgreSQL 16 and bootstraps the official `Data_Pack` + 90-day baseline if the database is empty.

## 2. Local Development Run (Without Docker)

```bash
# 1. Backend (Python 3.11+)
pip install -r backend/requirements.txt
cd backend
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8100

# 2. Frontend (Node 20+)
cd ../frontend
npm ci
npm run build
npm run start
```

## 3. Environment Variables (`.env.example`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./hydrocommand.db` (Postgres in Docker) | Persistent relational DB connection string |
| `JWT_SECRET_KEY` | *(set securely in production)* | HS256 JWT signing secret |
| `ENABLE_DEMO_ACCOUNTS` | `true` | Enables clearly separated demo role workspace access |
| `BACKEND_INTERNAL_URL` | `http://127.0.0.1:8100` (`http://backend:8100` in Docker) | Internal proxy target used by Next.js `next.config.mjs` |
| `LOG_LEVEL` | `INFO` | Structured JSON logging threshold |

## 4. CI Workflow Template

A ready-to-use GitHub Actions workflow running backend `pytest` + frontend `next build` is provided at `docs/ci-workflow-template.yml`. Copy it to `.github/workflows/ci.yml` when committing with GitHub `workflow` scope.

## 5. Key REST API Endpoints (`/api/v1`)

| Method & Path | Role Access | Purpose |
|---|---|---|
| `GET /health`, `GET /ready`, `GET /metrics` | Public | Liveness, DB readiness, Prometheus scrape |
| `GET /api/v1/public/summary` | Public | Landing page live stats |
| `POST /api/v1/auth/login`, `POST /api/v1/auth/demo/{role}`, `GET /api/v1/auth/me` | Public / Auth | Standard password login & demo workspace JWT |
| `GET /api/v1/dashboard` | Authenticated | Coordinator KPIs, top priorities, freshness warnings |
| `GET /api/v1/queue`, `GET /api/v1/queue/{dma_id}` | Authenticated | Dynamic fused priority queue & full explainability |
| `GET /api/v1/map` | Authenticated | Official GeoJSON polygons, centroids, critical sites |
| `GET /api/v1/cases`, `POST /api/v1/cases` | Auth / Coord+Admin | Case listing (crew-scoped for field crew) & creation |
| `POST /api/v1/cases/{id}/assign` | Coord+Admin | Human-approved crew dispatch with capacity checks |
| `POST /api/v1/cases/{id}/transition` | Coord/Admin/Own Crew | Persistent case state machine transitions |
| `POST /api/v1/cases/{id}/findings` | Own Crew/Coord/Admin | Field inspection finding submission & state sync |
| `GET /api/v1/crews` | Authenticated | Crew availability, shift, zone & remaining capacity |
| `GET /api/v1/analytics/timeseries` | Authenticated | 90-day baseline + official telemetry series |
| `GET /api/v1/reports`, `PATCH /api/v1/reports/{id}/location` | Auth / Analyst+Coord+Admin | Multilingual clusters & audited DMA override |
| `GET /api/v1/intelligence/evaluation` | Authenticated | Model evaluation JSON & external dataset manifest |
| `GET /api/v1/admin/health`, `POST /api/v1/admin/resilience/toggle` | Coord+Analyst+Admin / Admin | Live health, telemetry, module fault toggles, read-only mode |
| `GET /api/v1/admin/ingestion`, `POST .../upload`, `POST .../run-invalid-sample`, `GET .../rejected.csv` | Admin (read: Analyst+Coord) | Schema validation, CSV upload, rejection audit |
| `GET /api/v1/admin/scenarios`, `POST .../reset`, `POST .../replay/{code}` | Admin+Coord | Baseline reset & official Scenario A–E + B+C replay |
