# HydroCommand — Data Methodology & Provenance

## 1. Strict Provenance Separation

HydroCommand enforces a hard boundary between **official competition data**, **external open research datasets**, and **synthetic data generated for historical context and ML training**:

| Layer | Location | Provenance Tag | Purpose |
|---|---|---|---|
| Official Competition Pack | `data/official/Data_Pack/` | `official_sample` / `scenario_*` | Unchanged source of truth; SHA-256 hashed in `data/official/checksums.json` (29 files) |
| External Open Datasets | `data/external/source_manifest.json` + `external_priors.json` | External calibration & validation | Realistic leakage/demand/complaint priors + unseen external SCADA validation |
| 90-Day Historical Baseline | `data/synthetic/historical_baseline_90d.csv` | `synthetic_baseline_extension` | 720 rows (8 DMAs × 90 days) clearly labelled in DB, API, and UI charts |
| Synthetic Training Episodes | `data/synthetic/episodes_{train,val,test}.csv` (gitignored, reproducible via script) | `synthetic_episode_v1` | 40,000 train / 10,000 val / 10,000 test rows with strict episode & seed separation |

## 2. Official `Data_Pack` Handling & Known Quirks

All official files are validated against official JSON Schema Draft 2020-12 definitions in `Data_Pack/schemas/` (`backend/app/ingestion/validator.py`):
- **Idempotency:** Re-ingesting official files upserts by natural keys without duplicating metrics, reports, or work orders.
- **Literal `"null"` Normalization:** Official `work_orders.csv` contains literal `"null"` strings (e.g., `WO-9100`); normalized cleanly to SQL `NULL` / Python `None`.
- **Immutable Citizen Reports:** Duplicate reports (`duplicate_of`) and ambiguous landmarks are **never deleted**; deduplication links clusters while preserving raw counts alongside independent evidence counts.
- **Original Measurement Timestamps Preserved:** Under Scenario C (`stale`/`offline`), HydroCommand records feed degradation without overwriting the original sensor measurement timestamp (`2025-12-01T00:00:00Z`).
- **Invalid Ingestion Rejection:** Official `samples/invalid_ingest.csv` fails validation **6/6 rows rejected, 0 accepted**, logging sanitized reasons to `rejected_records` and downloadable via `/api/v1/admin/ingestion/rejected.csv`.
- **Zero Leakage Rule:** `ground_truth_tag` in official scenarios and `scenarios/scenario_{A..E}` are **never** used as model training data or inference features.

## 3. External Open Dataset Acquisition (28 Candidates Evaluated)

Script: `scripts/download_external_data.py` & `scripts/extract_external_priors.py`. Full transparent audit logged in `data/external/source_manifest.json`:

- **9 Datasets Downloaded & Used (`downloaded_sources: 9 / 28`):**
  1. `DS-01` **KIOS Real-World Leakage Repairs** (EUPL-1.2): 2,577 repair records (`repeated_report_rate=0.8665`, severity distribution) + 5-min flow series.
  2. `DS-02` **BattLeDIM Benchmark** (CC-BY-4.0): 105,120 5-min steps across 14 leak pipes (median leak duration 26.36 days, median peak flow 20.81).
  3. `DS-06` **BanglaPSG (Bangladesh Public Service Grievances)** (`Zenodo 17629031`, CC-BY-4.0): 6,105 authentic Bangladeshi Bangla municipal grievances including **971 Water-sector records**, 64 manually reviewed duplicate clusters, and 140 fuzzy duplicate pairs — integrated directly into Module 3 multilingual NLP training (`nlp-multilingual-tfidf-v1.1`) and the 60-pair hard duplicate detection benchmark.
  4. `DS-07` **Slovak Multisource WDN** (CC-BY-4.0): 8,737 hourly SCADA rows, 18 features, `fault_d7` labels — used as our **independent chronological external validation benchmark**.
  5. `DS-11` **German Hourly Water Demand** (CC-BY-4.0): 46,031 hourly rows (`weekend_to_weekday_ratio=0.9481`, `daily_cv=0.1222`, `p90_heat_demand_uplift=+0.199`, `median_night_to_avg_hourly_ratio=0.2191`) — used to calibrate synthetic baseline seasonality and heat-wave surges.
  6. `DS-12` **NYC 311 DEP Water System Complaints** (NYC Open Data): 1,800 real municipal water complaints — deduplicated and incorporated into Module 3 English complaint classifier training.
  7. `DS-18` **Burst Detection WDS Flows**: 35,040 hourly rows across 4 meters.
  8. `DS-20` **Smart Meter Water Consumption** (CC-BY-4.0) & `DS-28` **KIOS Household Water Usage** (EUPL-1.2): supplementary consumption priors.
- **19 Candidates Skipped/Unavailable:** Honestly recorded in `source_manifest.json` with exact reasons (`skipped_size_or_scope`, `unavailable`, `merged_into_DS-12`, `skipped_redundant`, `skipped_portal_js`).

## 4. Synthetic Generation Pipeline

Script: `scripts/generate_synthetic_data.py` (seed `202604`, schema `synth_v1.0`):
- **90-Day Baseline (`720` rows):** Anchored strictly to each official DMA's baseline scale with realistic weekly cycles, night-flow ratio priors from `DS-11`, and realistic sensor noise.
- **Training/Validation/Test Episodes (`40k / 10k / 10k`) + Hard OOD Stress-Test (`6,000` rows, `seed=202699`):** Generated with strictly disjoint episode IDs and random seeds across 5 physical/operational regimes (`normal_operation`, `physical_leak`, `billing_batch_artifact`, `demand_surge`, `combined_leak_and_demand`), realistic non-leaky routine/maintenance work orders across normal rows, and a separate ~2×-noise OOD stress split (weak incipient leaks, intermittent leaks, and 75%-unflagged silent billing spikes).
