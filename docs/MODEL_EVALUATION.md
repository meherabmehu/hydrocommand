# HydroCommand — Model Training, OOD Stress-Testing & Fusion Ablation Report

All four intelligence modules were **actually trained on CPU, saved as compact artifacts (`backend/artifacts/`, total 2.9 MB), and independently evaluated** via `scripts/train_models.py`. Full machine-readable metrics — including In-Distribution Test, Independent 6,000-row Hard OOD Stress-Test, External DS-07 Slovak WDN validation, 60-pair Hard Duplicate Detection, and 6-scenario Fusion Ablation — are committed in `reports/model_evaluation.json`.

> **Honest Scope Statement:** In-distribution synthetic scores measure generalization on controlled episode splits and must **not** be interpreted as real-world Dhaka utility field accuracy. Generalization and robustness are independently stressed using: (1) a **6,000-row Hard OOD Stress-Test (`seed=202699`)** with ~2× sensor noise, incipient 4.5–12.5% leaks, intermittent leaks, and 75%-unflagged silent billing spikes; (2) **unseen chronological SCADA from `DS-07` Slovak WDN**; and (3) **real Bangladeshi Bangla water grievances (`DS-06` BanglaPSG)**. The 2-row `holdout_injection.csv` is reported strictly as a development sanity check, not a statistically significant final benchmark.

---

## Key Audit Findings & Fixes Implemented

1. **Eliminated Work-Order Shortcut Leakage in Hydraulic Classifier:** Our independent Hard OOD Stress-Test caught that the initial synthetic training generator opened work orders on nearly all leak rows and never on normal rows — causing LightGBM to use `open_wo_age_days > 0` as a spurious shortcut (`0.0` OOD F1 on pre-WO leaks). Injecting realistic routine/maintenance WOs across normal episodes and making 60–65% of leaks occur prior to WO creation boosted **Hydraulic Hard OOD Stress Macro F1 from `0.4427` → `0.7016`** (`combined_stress` F1 `0.00 → 0.6890`, `physical_leak` F1 `0.00 → 0.4529`).
2. **Recovered Real Bangladeshi Bangla Grievance Dataset (`DS-06` BanglaPSG):** Recovered 6,105 real Bangla public grievances (including **971 Dhaka/Bangladesh Water grievances**, 64 manually reviewed duplicate clusters, and 140 fuzzy pairs) and aligned Bangla ZWNJ/ZWJ (`\u200c`/`\u200d`) normalization identically between training and runtime (`backend/app/intelligence/nlp.py`).
3. **Eliminated NLP Train/Test String Leakage & Toy Duplicate Benchmark:** Deduplicated repeated NYC 311 strings and grouped strictly by normalized-text SHA-1 and `DS-06` `Cluster_ID` (**verified `0` train/test string overlap and `0` official Data_Pack overlap**). Replaced the 10-pair trivial duplicate check (`F1 = 1.0`) with a challenging **60-pair Hard Duplicate Benchmark** (18 real reviewed BanglaPSG duplicates + 12 multilingual paraphrases + 30 hard negatives sharing DMA/WASA vocabulary), split into 24 tune / 36 held-out eval pairs (**held-out F1 `0.8947`**).

---

## Module 1 — Temporal Water Loss Detector (`temporal-lgbm-v1.0`, 585 KB)

- **Model:** Calibrated LightGBM (`CalibratedClassifierCV` sigmoid) on 15 strictly causal rolling features (MAD z-score, EWMA diff, one-sided CUSUM, 3-day slope, persistence days, apparent loss delta, negative apparent loss guard) + IsolationForest anomaly companion + deterministic statistical fallback.

| Evaluation Split | Accuracy | Precision | Recall | Macro F1 | Leak F1 | PR-AUC | FAR | Brier | ECE (10-bin) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Statistical Baseline (In-Dist Test) | 0.9949 | 0.9888 | 0.9357 | 0.9806 | 0.9615 | 0.9800 | 0.0008 | 0.0056 | 0.0442 |
| **Temporal LightGBM (In-Dist Test, n=10,000)** | **0.9989** | **0.9928** | **0.9914** | **0.9958** | **0.9921** | **0.9984** | **0.0005** | **0.0009** | **0.0005** |
| **Hard OOD Stress-Test (n=6,000, ~2× noise)** | **0.8910** | **0.4337** | **0.8038** | **0.7506** | **0.5634** | **0.7853** | **0.1006** | **0.0790** | **0.0846** |
| **External Unseen SCADA (`DS-07` Slovak WDN)** | **0.7903** | **0.8985** | **0.8677** | **0.4414** | **0.8829** | **0.8883** | **1.0000** | **0.1744** | **0.1824** |

- **Hard OOD Per-Regime Breakdown:** `combined_degraded_stress` recall `94.5%`, `intermittent_leak` recall `89.1%`, `weak_gradual_leak` (4.5–12.5% ramp under 2× noise) recall `62.0%`, `noisy_normal` FAR `10.2%`, `silent_billing_artifact` mean predicted leak prob `0.0503`.
- **External `DS-07` Honesty Note:** In `DS-07`'s chronological last 40% split, 91% of windows are active faults and confusion matrix `[[0, 312], [421, 2762]]` shows threshold drift (`FAR = 1.0` on the 312 non-fault windows) without local site recalibration — reported transparently rather than hidden.
- **Official Holdout (`holdout_injection.csv`, Development Sanity Check — 2 rows):** **2 / 2 PASSED** (`DMA-BRD-005` leak prob `0.998`, `DMA-UTT-011` leak prob `0.0007`).

---

## Module 2 — Hydraulic & Multi-Cause Classifier (`hydraulic-multicause-lgbm-v1.0`, 1.8 MB)

- **Model:** 5-class LightGBM (`normal`, `physical_leak`, `billing_artifact`, `heat_demand_surge`, `combined_stress`) over 20 causal water-balance, pressure, feed-degradation, and work-order features.

| Split | Accuracy | Macro F1 | `normal` F1 | `physical_leak` F1 | `billing_artifact` F1 | `heat_demand_surge` F1 | `combined_stress` F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **In-Dist Test (n=10,000)** | **0.9854** | **0.9137** | 0.9933 | 0.9402 | 0.9851 | 0.7833 | 0.8665 |
| **Hard OOD Stress-Test (n=6,000)** | **0.8797** | **0.7016** | 0.9327 | 0.4529 | **0.9908** | 0.4424 | 0.6890 |

---

## Module 3 — Multilingual Citizen Report NLP (`nlp-multilingual-tfidf-v1.1`, 546 KB)

- **Model:** Shared Unicode-normalized (`\u200c`/`\u200d` stripped) Word (1–2) + Char-WB (2–5) TF-IDF + class-balanced Logistic Regression.
- **Sources:** `DS-06` BanglaPSG Water (`971` authentic Dhaka/Bangladesh Bangla grievances), curated Bangla/English/Banglish utility phrasing (`204`), deduplicated `DS-12` NYC DEP water descriptors (`14`).
- **Leakage Verification:** `train_test_exact_text_overlap = 0`, `official_datapack_text_overlap = 0`.
- **Classification (Zero-Leakage Group-Split Test, n=299):** Accuracy **`0.7793`**, Macro F1 **`0.6460`** (`water_quality_or_other` `0.8780`, `low_pressure` `0.6286`, `no_water` `0.5773`, `suspected_leak` `0.5000`).
- **60-Pair Hard Duplicate Detection Benchmark (24 tune / 36 held-out eval, tuned threshold `0.470`):** Precision **`0.8500`**, Recall **`0.9444`**, F1 **`0.8947`**, False-Positive Merge Rate **`0.1667`**.

---

## Module 4 — Impact & Crew Prioritization (`impact-scipy-optimizer-v1.0`)

- Multi-criteria impact scoring (population served, critical sites, open SLA urgency) + SciPy `linear_sum_assignment` over shift, zone, skill, and remaining capacity constraints + deterministic greedy fallback.

---

## Quantitative Fusion Ablation Audit (`fusion-policy-v1.2`)

Executed automatically on an isolated database across Baseline and Official Scenarios A–E (`reports/model_evaluation.json` → `fusion_ablation_audit`):

| Scenario (Focus DMA) | Full 4-Role Fusion | Without Temporal | Without Hydraulic | Without NLP | Impact Fallback |
|---|---|---|---|---|---|
| **Baseline (`DMA-GUL-014`)** | Rank #1 · Prio `80.2` · Conf `0.92` | Rank #1 · Prio `69.9` · Conf `0.74` (deg) | Rank #1 · Prio `71.8` · Conf `0.74` (deg) | Rank #2 · Prio `83.9` · Conf `0.71` (deg) | Rank #1 · Prio `80.2` · Conf `0.74` (deg) |
| **Scenario A (`DMA-JTR-002`)** | `billing_batch_artifact` · Prio `26.7` | `billing_batch_artifact` · Conf `0.70` | `billing_batch_artifact` · Conf `0.54` | `billing_batch_artifact` · Conf `0.62` | `billing_batch_artifact` · Conf `0.62` |
| **Scenario B (`DMA-DHN-003`)** | **Conflict=True** · Prio `53.2` · Conf `0.46` | Conflict missed (`temporal` off) · deg | **Conflict=True** · Conf `0.28` (deg) | Normal (no citizen reports) · deg | **Conflict=True** · Conf `0.28` (deg) |
| **Scenario C (`DMA-GUL-014`)** | Rank #1 · Prio `79.8` · **Conf `0.52` (deg)** | Rank #1 · Conf `0.34` (deg) | Rank #1 · Conf `0.34` (deg) | Rank #1 · Conf `0.23` (deg) | Rank #1 · Conf `0.34` (deg) |
| **Scenario D (`DMA-MDP-007`)** | `combined_leak_and_demand` · Prio `78.2` | Prio `56.0` · Conf `0.70` (deg) | Prio `70.2` · Conf `0.71` (deg) | Prio `84.8` · Conf `0.71` (deg) | Prio `78.2` · Conf `0.71` (deg) |
| **Scenario E (`DMA-GUL-014`)** | **Rank #4 · Prio `28.9`** (resolved) | Rank #4 · Prio `28.7` (deg) | Rank #2 · Prio `19.9` (deg) | Rank #4 · Prio `28.9` (deg) | Rank #4 · Prio `28.9` (deg) |

Every single module outage triggers `degraded_mode=True`, lowers confidence explicitly, preserves non-crashing ranked output, and proves why all 4 roles are required (e.g., Scenario B conflict detection explicitly requires both Temporal SCADA and NLP citizen reports).
