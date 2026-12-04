# HydroCommand — Complete Rulebook Verification & Testing Guide (100-Mark Checklist)

> **Purpose:** Ei guide-ta follow kore tumi **NSUCEC NeuraHack 2026 Final Rulebook-er protita point** ekta ekta kore nijero laptop-e run kore check korte parbe — kothay click korbe, kon link-e jabe, kon account diye login korbe, ar ki output dekhle bujhbe kaj **100% thikmoto hocche**!

---

## Section 0: Local Run Setup (Ports `8100` & `3100`)

Ager kono project-er sathe port clash avoid korar jonno HydroCommand ekhon **Backend `8100`** ar **Frontend `3100`** port-e run korbe.

### Terminal #1 — Backend Server (`http://localhost:8100`)
```powershell
cd C:\Users\USER\Desktop\hydrocommand
.\.venv\Scripts\Activate.ps1
pip install scikit-learn==1.6.1
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8100
```
**Expected Output (Thik hole ja dekhbe):**
- Kono `InconsistentVersionWarning` ashbe na.
- `INFO: Application startup complete.`
- `INFO: Uvicorn running on http://0.0.0.0:8100`

### Terminal #2 — Frontend Server (`http://localhost:3100`)
```powershell
cd C:\Users\USER\Desktop\hydrocommand\frontend
npm install next@14.2.35
$env:BACKEND_INTERNAL_URL="http://127.0.0.1:8100"
npx next dev -H 0.0.0.0 -p 3100
```
**Expected Output (Thik hole ja dekhbe):**
- `▲ Next.js 14.2.35`
- `- Local: http://localhost:3100`
- `✓ Ready`

### Quick 10-Second Sanity Check
Browser-e ei 3 ta link khule check koro:
1. `http://localhost:8100/health` → `{"status":"ok","service":"hydrocommand-api","version":"1.0.0"}`
2. `http://localhost:8100/ready` → `{"status":"ready","dmas_loaded":8}`
3. `http://localhost:3100` → HydroCommand Landing Page open hobe ebong **Monitored DMAs: 8** live dekhabe.

---

## Section 1: All Login Links & Credentials (4 Actors, 5 Accounts)

**Common Sign-In Page:** `http://localhost:3100/signin`
- **Bame (Left):** Standard Username + Password login (real JWT authentication).
- **Dane (Right):** Clearly separated **Demo Workspace Selection** (1-click korei oi role-er real JWT niye dhuka jabe).

| # | Actor / Role | Login URL | Username | Password | Default Landing Page |
|---|---|---|---|---|---|
| 1 | **Control Room Coordinator** | `http://localhost:3100/signin` | `coordinator` | `demo-coordinator-2026` | `http://localhost:3100/coordinator/dashboard` |
| 2a | **Field Crew (`CREW-N1`, Available)** | `http://localhost:3100/signin` | `crew_night_1` | `demo-crew-2026` | `http://localhost:3100/crew/tasks` |
| 2b | **Field Crew (`CREW-N2`, Busy / RBAC Test)** | `http://localhost:3100/signin` | `crew_night_2` | `demo-crew2-2026` | `http://localhost:3100/crew/tasks` |
| 3 | **NRW Analyst** | `http://localhost:3100/signin` | `analyst` | `demo-analyst-2026` | `http://localhost:3100/analyst/analytics` |
| 4 | **System Admin** | `http://localhost:3100/signin` | `admin` | `demo-admin-2026` | `http://localhost:3100/admin/health` |

---

## Section 2: All 14 Unique Application Pages (Direct Links)

| # | Page Name | Direct URL | Allowed Roles |
|---|---|---|---|
| 1 | Landing Page | `http://localhost:3100/` | Public |
| 2 | Sign In & Workspace Selection | `http://localhost:3100/signin` | Public |
| 3 | Coordinator Command Dashboard | `http://localhost:3100/coordinator/dashboard` | Coordinator, Analyst, Admin |
| 4 | Interactive DMA Map | `http://localhost:3100/coordinator/map` | Coordinator, Analyst, Admin |
| 5 | Priority Queue & Evidence | `http://localhost:3100/coordinator/queue` | Coordinator, Analyst, Admin |
| 6 | Case & Crew Management | `http://localhost:3100/coordinator/cases` | Coordinator, Admin |
| 7 | Field Crew Assigned Tasks (Mobile) | `http://localhost:3100/crew/tasks` | Field Crew, Coordinator, Admin |
| 8 | Field Investigation & Resolution | `http://localhost:3100/crew/investigation` | Field Crew, Coordinator, Admin |
| 9 | Water Loss Analytics | `http://localhost:3100/analyst/analytics` | Analyst, Coordinator, Admin |
| 10 | Citizen Report Intelligence | `http://localhost:3100/analyst/reports` | Analyst, Coordinator, Admin |
| 11 | AI Fusion & Explainability | `http://localhost:3100/analyst/intelligence` | Analyst, Coordinator, Admin |
| 12 | System Health & Monitoring | `http://localhost:3100/admin/health` | Admin |
| 13 | Data Ingestion & Validation | `http://localhost:3100/admin/ingestion` | Admin |
| 14 | Scenario Replay & Audit | `http://localhost:3100/admin/scenarios` | Admin |

---

## Section 3: Rulebook Point-by-Point Verification (All 100 Marks)

---

### Criterion 1: Intelligence, Real Trained Models & Adaptive Fusion (25 Marks)

#### Point 1.1 — 4 Real Trained CPU-Light Models + Honest Validation
- **Login as:** `analyst` / `demo-analyst-2026`
- **Go to:** `http://localhost:3100/analyst/intelligence`
- **Verify:**
  - [ ] **Honest Validation Notice Banner** upore show korche (explicitly bolche synthetic test score real Dhaka utility field accuracy noy).
  - [ ] **4 ta Trained Module Card** dekhache real saved artifacts (`backend/artifacts/`, total 2.4 MB) & `reports/model_evaluation.json` theke:
    1. **Temporal Water Loss (`temporal-lgbm-v1.0`):** Synth PR-AUC `0.9973`, Macro F1 `0.9952`, **DS-07 External Unseen SCADA F1 `0.8829`**, **Official Holdout 2/2 PASS**.
    2. **Hydraulic & Cause (`hydraulic-multicause-lgbm-v1.0`):** 5-Class Accuracy `0.9885`, Macro F1 `0.9464`.
    3. **Multilingual NLP (`nlp-multilingual-tfidf-v1.0`):** Group-Split Acc `0.8893`, Macro F1 `0.8116`, Duplicate Pair F1 `1.0`.
    4. **Impact & Crew Ranker (`impact-scipy-optimizer-v1.0`):** SciPy Linear Assignment + deterministic fallback, **9 / 28 external datasets downloaded (incl. `DS-06` BanglaPSG)**.

#### Point 1.2 — Adaptive Fusion Separation (Priority vs Likelihood vs Confidence) & Explainability
- **Go to:** `http://localhost:3100/coordinator/queue` (Coordinator ba Analyst hishebe)
- **Verify:**
  - [ ] Table-e protita DMA-r jonno **3 ta alada metric** ache: **Priority Score**, **Leak Prob (%)**, ebong **Confidence (%)** — ekta arektar sathe mishe jayni.
  - [ ] Jekono DMA click korle dane panel-e show korbe:
    - Plain-language **Evidence Summary (English)**
    - **Contributing Factors** (exact signal values)
    - **Alternative Explanations** (other possible causes)
    - **Uncertainty & Freshness Note** (latest UTC timestamp + staleness minutes)
    - **Recommended Crew Fit** (`CREW-N1`, shift, type)
    - **Bangla Operational Alert (বাংলা)** (evidence-grounded, zero hallucination)
    - **Human Decision Boundary** notice

#### Point 1.3 — Multilingual Citizen Report NLP (BN / EN / Banglish) & Deduplication
- **Login as:** `analyst` / `demo-analyst-2026`
- **Go to:** `http://localhost:3100/analyst/reports`
- **Verify:**
  - [ ] Upore **Total Raw Reports** ar **Unique Independent** alada dekha jacche (duplicates never inflate independent evidence count).
  - [ ] Table-e Bangla (`bn`), English (`en`), ar Banglish report-gulo classified ache (`issue_category`, `severity_est`).
  - [ ] Duplicate report-e `Duplicate of ...` badge ache ebong **original raw report delete hoyni**.
  - [ ] Kono report-e **"Edit DMA"** click koro → notun DMA choose koro → Reason lekho (e.g. `Landmark verified`) → **Save** → check koro `Audited override by analyst (hint: ...)` dekhache ebong original report hint intact ache!

---

### Criterion 2: Operator Application, RBAC & Case Workflow (20 Marks)

#### Point 2.1 — Municipal Utility UI, Bilingual Toggle & Responsive Layout
- **Login as:** `coordinator` / `demo-coordinator-2026`
- **Go to:** `http://localhost:3100/coordinator/dashboard`
- **Verify:**
  - [ ] Clean white/light-slate municipal design — kono cartoon art, glowing gradient, ba fake static numbers nai.
  - [ ] Top-right-e **EN / বাংলা** toggle click koro → sidebar labels ebong title বাংলা-য় change hocche; Bangla alerts readable.
  - [ ] Browser-e `F12` → Mobile Toggle (`360px` / `390px` / `768px` / `1440px`) check koro → mobile-e hamburger drawer open hoy, kono horizontal overflow/broken layout nai.

#### Point 2.2 — Interactive DMA Map + Offline Fallback
- **Go to:** `http://localhost:3100/coordinator/map`
- **Verify:**
  - [ ] OpenStreetMap-e official GeoJSON polygons (`DMA-GUL-014` Gulshan-2, `DMA-MDP-007` Mirpur-10) ar baki 6 DMA-r centroid markers dekhache.
  - [ ] DMA click korle dane inspector-e clearly lekha thakbe **`Official Data_Pack GeoJSON polygon`** vs **`Centroid marker only (official polygon not in Data_Pack)`**.
  - [ ] Filter buttons (**All 8 DMAs / High Priority / Evidence Conflicts / Delayed/Offline**) ebong **Show Critical Sites** checkbox kaj korche.
  - [ ] Map-er top-right-e **"Offline Schematic View"** button click koro → clean interactive SVG Dhaka coordinate map render hobe (offline thakleo map break kore na!).

#### Point 2.3 — End-to-End Persistent Case State Machine & Crew Constraints
- **Step A (Coordinator creates & assigns):**
  1. Login as `coordinator` / `demo-coordinator-2026`.
  2. Go to `http://localhost:3100/coordinator/queue` → Select `DMA-MDP-007` → Note lekho → Click **"Open Investigation Case for DMA-MDP-007"**.
  3. Go to `http://localhost:3100/coordinator/cases` → Notun case select koro (status: `detected`) → Click **"Mark Reviewed"** (status: `reviewed`).
  4. **Crew Constraint Check:** Dropdown theke **`CREW-N2` (busy)** select kore **"Assign Crew"** click koro → **RED error ashbe** (backend `400` busy crew block korche!).
  5. Ebar **`CREW-N1` (available)** select kore **"Assign Crew"** click koro → **GREEN success**, status hoye jabe `assigned`!
- **Step B (Wrong Crew RBAC Isolation Check):**
  1. Sidebar niche **"Switch Role"** → Sign in with `crew_night_2` / `demo-crew2-2026`.
  2. Go to `http://localhost:3100/crew/tasks` → `CREW-N1`-er case ekhane **dekhabe na** (cross-crew isolation enforced!).
- **Step C (Assigned Field Crew Mobile Resolution):**
  1. Switch Role → Sign in with `crew_night_1` / `demo-crew-2026`.
  2. Go to `http://localhost:3100/crew/tasks` → `CREW-N1`-er assigned case dekhabe → Click **"Acknowledge Task"** (status: `acknowledged`).
  3. Click **"Open Investigation"** (`http://localhost:3100/crew/investigation`) → Click **"Start On-Site Work"** (status: `in_progress`).
  4. Inspection form fill koro: Leak Confirmed = `Yes`, Pressure Drop + Visible Water check dao, Notes lekho (e.g. `150mm pipe joint repaired`), Recommended Status = `Completed / Resolved on Site` → Click **"Submit Field Findings"** → status synced to `resolved`!
- **Step D (Coordinator Closure):**
  1. Switch back to `coordinator` → `http://localhost:3100/coordinator/cases` → Submitted field findings niche dekhabe → Click **"Close Case"** → status `closed` & priority queue recalculated!

#### Point 2.4 — Strict Backend RBAC Boundary Check (NRW Analyst)
- **Login as:** `analyst` / `demo-analyst-2026`
- **Verify:**
  - [ ] Go to `http://localhost:3100/coordinator/queue` → Case create button dekhabe na (`Read-only view for NRW Analyst`).
  - [ ] Browser-e direct type koro `http://localhost:3100/admin/health` → **"Access Restricted for Your Role"** page dekhabe (backend API-o `403 Forbidden` return kore).

---

### Criterion 3: Data Ingestion, Provenance & Official Scenarios A–E + B+C (15 Marks)

#### Point 3.1 — Official vs Synthetic Provenance Separation
- **Login as:** `analyst` / `demo-analyst-2026`
- **Go to:** `http://localhost:3100/analyst/analytics`
- **Verify:**
  - [ ] Dual-axis Recharts line charts load hocche (**Night Flow vs Apparent Loss %** ebong **Inflow vs Metered Consumption**).
  - [ ] **"Include Generated 90-Day Synthetic Baseline History"** checkbox ON/OFF korle chart ebong provenance banner clearly **Official Data_Pack** vs **Synthetic Baseline** alada dekhache.
  - [ ] Nicher table-e protita row-e green `Official Data_Pack` ba gray `Synthetic Baseline` badge ache.

#### Point 3.2 — Official JSON Schema Validation & `invalid_ingest.csv` Rejection
- **Login as:** `admin` / `demo-admin-2026`
- **Go to:** `http://localhost:3100/admin/ingestion`
- **Verify:**
  - [ ] Top cards-e Official Metrics, Synthetic 90d Baseline, Scenario Metrics alada count dekhache.
  - [ ] Click **"Test invalid_ingest.csv"** → Green banner dekhabe: **`0 accepted, 6 rejected safely against official JSON Schema Draft 2020-12`**.
  - [ ] Nicher **Rejected Records** table-e 6 ta invalid row-er sanitized error reason dekhabe.
  - [ ] Click **"Download Rejected CSV"** → `hydrocommand_rejected_records.csv` download hobe!

#### Point 3.3 — Official Scenario Replay Verification (A, B, C, B+C, D, E — Zero Hardcoding)
- **Login as:** `admin` / `demo-admin-2026`
- **Go to:** `http://localhost:3100/admin/scenarios`
- Keep **"Reset to baseline before each replay"** checked (✓). Click each scenario button one by one and verify the live **Before vs After Diff Table**:

| Replay Button | Target DMA(s) | Exact Expected Verification Result |
|---|---|---|
| **Reset to Official Baseline** | All 8 DMAs | `DMA-GUL-014` #1 (`priority ~80.2`, `physical_leak`), all feeds `live`. |
| **Replay Scenario A** | `DMA-JTR-002` | Cause becomes **`billing_batch_artifact`**, priority drops low (`~26.7`), `review_required=True`, NOT routed to acoustic leak crew, NEVER called theft. |
| **Replay Scenario B** | `DMA-DHN-003` | **`Conflict`** flag active (`report_driven_verification`), confidence capped (`~46%`), sensor remains **`live`**. |
| **Replay Scenario C** | `DMA-GUL-014`, `DMA-MDP-007` | Global ingest `DEGRADED`; `DMA-GUL-014` becomes **`stale`** (`Degraded`, conf `~52%`, original timestamp `2025-12-01T00:00:00` preserved on `/admin/health`); `DMA-MDP-007` becomes **`offline`** (`Degraded`, conf `~38%`); `DMA-DHN-003` stays **`live`**. |
| **Replay Combined B + C** | `DMA-DHN-003`, `DMA-GUL-014`, `DMA-MDP-007` | Both **Conflict** (`DMA-DHN-003`, live) AND **Stale/Offline** (`DMA-GUL-014` stale, `DMA-MDP-007` offline) coexist cleanly in the same diff table! |
| **Replay Scenario D** | `DMA-MDP-007` | Distinguishes heat-wave demand surge from superimposed leak → **`combined_leak_and_demand`** (`priority ~78.2`, high conf `~89%`). |
| **Replay Scenario E** | `DMA-GUL-014` (`WO-8831`) | `WO-8831` & `CASE-WO-8831` closed → `DMA-GUL-014` priority drops dramatically (**`80.2 → 28.9`**) and rank drops (**`#1 → #4`**)! |

*(Replay test shesh hole **"Reset to Official Baseline"** click kore fresh baseline-e fire esho!)*

---

### Criterion 4: Resilience, Partial Failure & Safe Behavior (15 Marks)

- **Login as:** `admin` / `demo-admin-2026`
- **Go to:** `http://localhost:3100/admin/health`
- **Verify:**
  1. **Individual Model Outage Fallback:**
     - [ ] **Role 1: Temporal Water Loss**-e **"Simulate Outage"** click koro → Amber warning banner ashbe.
     - [ ] Go to `http://localhost:3100/coordinator/queue` → App crash kore nai, all 8 DMAs still ranked with safe fallback banner (`temporal disabled — safe fallback rules applied`).
     - [ ] `/admin/health`-e fire eshe **"Restore Module"** click koro. (Same test Roles 2, 3, 4-er jonnoo kaj kore!)
  2. **Read-Only Degraded Mode:**
     - [ ] `/admin/health`-e **"Enable Read-Only Degraded Mode"** click koro.
     - [ ] `/coordinator/queue`-te giye data pora jabe (`200 OK`), kintu **"Open Investigation Case"** click korle backend safely block korbe (`HTTP 503: Platform is in read-only degraded mode`).
     - [ ] `/admin/health`-e fire eshe **"Disable Read-Only Mode"** click koro.
  3. **Safe Guardrails Verification:**
     - [ ] Kono page-ei auto valve shutoff, automatic supply disconnect, automatic bill edit, ba theft accusation nai — sob dispatch human-approved & logged in **Recent Audit Log** (`/admin/scenarios`).

---

### Criterion 5: Deployment, Observability, Tests & Load Testing (15 Marks)

#### Point 5.1 — Live Observability Endpoints
Browser-e direct check koro:
- [ ] **Liveness:** `http://localhost:8100/health`
- [ ] **Readiness:** `http://localhost:8100/ready`
- [ ] **Prometheus Metrics:** `http://localhost:8100/metrics` (dekhbe `hydrocommand_http_requests_total`, `hydrocommand_http_request_duration_seconds`, `hydrocommand_degraded_dmas`, `hydrocommand_fallback_activations_total`, `hydrocommand_scenario_replays_total`)
- [ ] **Interactive Swagger OpenAPI:** `http://localhost:8100/docs`

#### Point 5.2 — Automated Backend Pytest Suite (8 / 8 Tests)
Notun PowerShell-e run koro:
```powershell
cd C:\Users\USER\Desktop\hydrocommand
.\.venv\Scripts\Activate.ps1
pytest -v backend/tests/
```
**Expected Output:** `8 passed` (ingestion, invalid CSV rejection, report override, unauthenticated 401, RBAC 403, full case lifecycle + crew isolation, all 6 scenarios A–E + B+C, all 4 model outage fallbacks + read-only 503).

#### Point 5.3 — Real Concurrency Load Test (10 / 25 / 50 Users)
Backend `8100` chalu thaka obosthay run koro:
```powershell
cd C:\Users\USER\Desktop\hydrocommand
.\.venv\Scripts\Activate.ps1
python scripts/run_load_test.py http://127.0.0.1:8100
```
**Expected Output:**
- Real measured throughput (RPS), p50 / p95 / p99 latency, ebong **0 errors (0.0%)** for 10, 25, and 50 concurrent users.
- Results saved to `reports/load_test_results.json` ebong automatically show kore `http://localhost:3100/admin/scenarios` page-e!

#### Point 5.4 — Docker Compose Production Stack (PostgreSQL 16 + FastAPI + Next.js)
```powershell
copy .env.example .env
docker compose up --build -d
```
- Verified files: `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `backend/alembic/versions/54bd5cac6fbb_initial_schema.py`.

---

### Criterion 6: Documentation & Problem Understanding (10 Marks)

Check koro repo-te ei sob documentation complete ache:
- [ ] `README.md` — Project overview, quick start, credentials, verified results
- [ ] `docs/ARCHITECTURE.md` — CPU-only modular monolith diagram, RBAC matrix, 19 tables
- [ ] `docs/DATA_METHODOLOGY.md` — Official `Data_Pack` checksums, quirks, 28 external candidates (9 downloaded incl. `DS-06` BanglaPSG), synthetic + OOD stress-test pipeline
- [ ] `docs/MODEL_EVALUATION.md` — All 4 trained models, Synth vs External DS-07 vs Official Holdout 2/2
- [ ] `docs/RESPONSIBLE_DESIGN.md` — Human-in-the-loop safety guardrails, privacy/redaction, bilingual accessibility
- [ ] `docs/SCENARIO_VERIFICATION.md` — Exact verified before/after table for Scenarios A–E & B+C
- [ ] `docs/RESILIENCE_AND_LOAD_TEST.md` — All failure modes + real 10/25/50 load-test results
- [ ] `docs/DEPLOYMENT_AND_API.md` — Docker, local setup, env vars, full API table
- [ ] `docs/LIVE_DEMO_GUIDE.md` — 5-minute presentation walkthrough
- [ ] `docs/REQUIREMENTS_COVERAGE.md` — 100-mark rubric traceability matrix + honest limitations

---

## Section 4: 5-Minute Live Judge Demo Script (Presentation Flow)

1. **0:00 – 0:30 (`/` → `/signin`):** Live platform stats dekhao, decision-support safety boundary bolo, ebong standard login vs clearly separated Demo Workspace dekhao.
2. **0:30 – 1:45 (Coordinator):** Dashboard-e **EN/বাংলা** toggle & Bangla alerts dekhao → Map-e official polygons vs centroid markers & **Offline Schematic View** click koro → Priority Queue-te Priority vs Likelihood vs Confidence dekhiye Case open koro → Cases page-e busy `CREW-N2` refusal (`400`) dekhiye `CREW-N1` assign koro.
3. **1:45 – 2:30 (Field Crew `CREW-N1`):** Mobile task card-e Acknowledge → Field Investigation submit → Coordinator-e synced `resolved` state dekhao.
4. **2:30 – 3:30 (NRW Analyst):** Water Loss Analytics-e **Synthetic Baseline toggle** ON/OFF dekhao → Citizen Reports-e Raw vs Deduplicated clusters & audited DMA edit dekhao → AI Fusion page-e 4 trained models + DS-07 external validation + 2/2 official holdout dekhao.
5. **3:30 – 5:00 (System Admin):** Scenario Replay-te **Scenario A**, **Combined B+C**, ebong **Scenario E** (`DMA-GUL-014` drops `#1 → #4`) live before/after diff dekhao → Ingestion-e **Test `invalid_ingest.csv`** (6/6 rejected) dekhao → Health-e **Simulate Outage** + **Prometheus `/metrics`** + **Load-Test Table (10/25/50 users, 0% error)** dekhiye finish koro!

---

## Section 5: Common Judge Questions & Honest Ready Answers

- **Q: "Are your 99% model scores real Dhaka utility accuracy?"**
  - **A:** "No — we explicitly separate synthetic episode test scores (`0.997` PR-AUC) from real-world transfer. For real-world generalization, we evaluated on unseen chronological SCADA from the Slovak Multisource WDN dataset (`DS-07`, Leak F1 `0.8829`, clearly showing domain shift) and passed 2/2 on the official `holdout_injection.csv`."
- **Q: "Did you hardcode Scenario A–E outcomes?"**
  - **A:** "Zero hardcoding. Clicking any scenario ingests the actual official CSV/JSON files through our schema validator, updates the database and replay clock, runs all 4 trained modules + adaptive fusion policy, and computes real before/after diffs."
- **Q: "What happens if an AI model crashes or SCADA goes offline?"**
  - **A:** "Each of the 4 modules can fail independently — we can simulate any module outage live on `/admin/health` and show the platform degrading gracefully with capped confidence and fallback rules instead of crashing. Under Scenario C, stale/offline DMAs degrade individually while healthy DMAs remain live and original measurement timestamps are never overwritten."
- **Q: "Does HydroCommand close valves or accuse customers of water theft?"**
  - **A:** "Never. It is strictly decision-support with human-in-the-loop approval. Commercial billing artifacts (like Scenario A) are routed to billing/meter verification, never labelled as theft and never sent to excavation crews."
