# HydroCommand — Official Scenario Verification Report (A–E & Combined B+C)

All six scenario replays (`A`, `B`, `C`, `B+C`, `D`, `E`) are executed through the **real ingestion, schema validation, 4-module inference, and adaptive fusion pipeline** (`backend/app/scenarios/replay.py`) with **zero hardcoded scenario outcomes**. Automated assertions are verified in `backend/tests/test_scenarios_and_resilience.py` (`pytest -v` — 8/8 passing).

## Verified End-to-End Outcomes

| Scenario | Official Files Applied | Target DMA(s) | Verified Live Pipeline Behavior | Status |
|---|---|---|---|---|
| **Baseline** | Official `Data_Pack` + 90-day baseline | All 8 DMAs | `DMA-GUL-014` ranked #1 (`priority=80.2`, physical leak with open `WO-8831` & 2/3 independent reports); `CREW-N1` recommended. | **PASS** |
| **Scenario A** (Billing Artifact) | `scenario_A_billing_artifact/` | `DMA-JTR-002` | Classified as `billing_batch_artifact` (`priority=26.7`, `review_required=True`, `degraded_mode=False`). Explicitly routed to billing/meter check, **not** acoustic excavation crew; never labelled theft. | **PASS** |
| **Scenario B** (Conflicting Evidence) | `scenario_B_conflicting_evidence/` | `DMA-DHN-003` | Flat physical SCADA vs citizen reports triggers `conflict_detected=True`, classified `report_driven_verification`, confidence capped (`0.46`), `priority=53.2`, `review_required=True`, sensor stays `live`. | **PASS** |
| **Scenario C** (Stale / Offline Telemetry) | `scenario_C_stale_offline/` | `DMA-GUL-014`, `DMA-MDP-007` | `global_ingest_status=degraded`; `DMA-GUL-014` marked `stale` (`conf=0.52`, `degraded_mode=True`, original `latest_metric_ts=2025-12-01T00:00:00+00:00` preserved); `DMA-MDP-007` marked `offline` (`conf=0.38`, `degraded_mode=True`); unaffected `DMA-DHN-003` remains `live`. | **PASS** |
| **Combined B + C** | Scenario B + Scenario C on same baseline | `DMA-DHN-003`, `DMA-GUL-014`, `DMA-MDP-007` | Both conflict (`DMA-DHN-003` live + `conflict_detected=True`) and degraded feeds (`DMA-GUL-014` stale + `DMA-MDP-007` offline) coexist cleanly without clobbering one another. | **PASS** |
| **Scenario D** (Heat-Wave Demand + Leak) | `scenario_D_demand_surge_vs_leak/` | `DMA-MDP-007` | Distinguishes citywide hot-weather demand surge from true superimposed leak (`combined_leak_and_demand`, `priority=78.2`, `conf=0.887`). | **PASS** |
| **Scenario E** (Field Resolution Loop) | `scenario_E_resolution_loop/` | `DMA-GUL-014` (`WO-8831`) | Partial `WO-8831` update merges `closed` preserving `assignee_role=crew_lead_night` and `resolution_code=leak_repaired`; `CASE-WO-8831` syncs to `closed`; `DMA-GUL-014` priority drops **`80.2 → 28.9`** and rank drops **`#1 → #4`**. | **PASS** |

## Reproduction Command

```bash
pytest -v backend/tests/test_scenarios_and_resilience.py
```

Or interactively via **System Admin → Scenario Replay (`/admin/scenarios`)** with live Before vs After diff tables.
