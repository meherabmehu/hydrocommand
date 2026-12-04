# HydroCommand — Model Training, OOD Stress-Testing & Fusion Ablation Report (`v2.0` Ensembles)

All four intelligence modules are **CPU-only, genuinely trained multi-family ensembles saved as compact artifacts (`backend/artifacts/`, total `7.5 MB`)**, and independently evaluated via `scripts/train_models.py`. Full machine-readable metrics — In-Distribution Test, Independent 6,000-row Hard OOD Stress-Test, External `DS-07` Slovak WDN validation, 60-pair Hard Duplicate Detection, and 6-scenario Fusion Ablation — are committed in `reports/model_evaluation.json`.

> **Honest Scope Statement:** In-distribution synthetic scores measure generalization on controlled episode splits and must **not** be interpreted as real-world Dhaka utility field accuracy. Generalization and robustness are independently stressed using: (1) a **6,000-row Hard OOD Stress-Test (`seed=202699`)** with ~2× sensor noise, incipient 4.5–12.5% leaks, intermittent leaks, and 75%-unflagged silent billing spikes; (2) **unseen future chronological SCADA from `DS-07` Slovak WDN**; and (3) **real Bangladeshi Bangla water grievances (`DS-06` BanglaPSG)**. The 2-row `holdout_injection.csv` is reported strictly as a development sanity check.

---

## Key Scientific Engineering Upgrades (`v1.0 → v2.0`)

1. **Eliminated Absolute-Level Shortcuts & Train/Serving Skew:** Removed absolute-level ratio shortcuts (`apparent_loss_ratio_inflow`, `night_to_avg_inflow_ratio`) per Rulebook Section 12 (*"Measure change against each DMA's own baseline, not absolute levels"*), fixed an offline `med_in` walrus-operator scaling bug in `scripts/generate_synthetic_data.py` so training and runtime features match 100% identically, and engineered 5 strictly causal physics-interaction features (`leak_joint_index`, `demand_co_movement`, `billing_divergence_index`, `persistence_x_cusum`, `ewma_to_spot_ratio`).
2. **Upgraded to Heterogeneous 3-Family Calibrated Ensembles + Epistemic Uncertainty:** Replaced single tree models with regularized soft-voting ensembles (**LightGBM + HistGradientBoosting + ExtraTrees**) trained with physically-coupled training-only noise randomization. Runtime emits `ensemble_std` across model families to dampen confidence when models disagree.
   - **Temporal Hard OOD Stress-Test:** Macro F1 **`0.7506 → 0.8598`** (`+10.9%`), Leak F1 **`0.5634 → 0.7446`** (`+18.1%`), PR-AUC **`0.7853 → 0.8348`**, FAR **`10.06% → 2.67%`** (**3.8× reduction**), Calibration ECE **`0.0846 → 0.0309`**.
   - **External `DS-07` Slovak WDN (3,495 unseen future hours):** PR-AUC **`0.8883 → 0.9260`**, Macro F1 **`0.4414 → 0.5192`**, Leak F1 **`0.8829 → 0.8915`**.
   - **Hydraulic Hard OOD Stress-Test:** Macro F1 **`0.4427 (pre-audit) → 0.7016 (v1) → 0.7353 (v2)`**.
3. **Zero-Leakage Multilingual NLP Ensemble & Multi-Signal Duplicate Scorer (`nlp-multilingual-ensemble-v2.0`):** Upgraded to a 3-model soft-voting ensemble (**Calibrated LinearSVC + LogisticRegression + Calibrated SGD**) over pure distributional Word (1–3) + Char-WB (2–5) TF-IDF (**`0` train/test overlap, `0` Data_Pack overlap, `0` weak-label keyword leakage**), paired with a **Category + Zone + Stopword-Deweighted Multi-Signal Duplicate Scorer** that cuts False-Positive Merge Rate **3× (`16.67% → 5.56%`)** and lifts held-out 36-pair F1 **`0.8947 → 0.9444`**.

---

## Module 1 — Temporal Water Loss Ensemble (`temporal-ensemble-v2.0`, 861 KB)

- **Model:** 3-family sigmoid-calibrated soft-voting ensemble (`Calibrated LightGBM 0.45 + Calibrated HistGB 0.35 + Calibrated ExtraTrees 0.20`) over 18 baseline-relative causal & physics-interaction features + IsolationForest companion + MAD/CUSUM statistical fallback.

| Evaluation Split | Accuracy | Precision | Recall | Macro F1 | Leak F1 | PR-AUC | FAR | Brier | ECE (10-bin) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Statistical Baseline (In-Dist Test) | 0.9953 | 0.9866 | 0.9457 | 0.9816 | 0.9657 | 0.9909 | 0.0010 | 0.0105 | 0.0516 |
| **Temporal Ensemble v2.0 (In-Dist Test, n=10,000)** | **0.9990** | **0.9986** | **0.9871** | **0.9961** | **0.9928** | **0.9981** | **0.0001** | **0.0010** | **0.0014** |
| **Hard OOD Stress-Test (n=6,000, ~2× noise)** | **0.9545** | **0.7316** | **0.7581** | **0.8598** | **0.7446** | **0.8348** | **0.0267** | **0.0349** | **0.0309** |
| **External Unseen SCADA (`DS-07` Slovak WDN)** | **0.8074** | **0.9158** | **0.8684** | **0.5192** | **0.8915** | **0.9260** | **0.8141** | **0.1521** | **0.1810** |

- **Hard OOD Per-Regime Breakdown:** `combined_degraded_stress` recall `96.3%`, `intermittent_leak` recall `84.8%`, `noisy_normal` FAR `2.62%` (down from `10.17%`), `noisy_heat_surge` FAR `4.17%` (down from `10.00%`), `silent_billing_artifact` mean predicted leak prob `0.0458`.
- **Official Holdout (`holdout_injection.csv`, Development Sanity Check — 2 rows):** **2 / 2 PASSED**.

---

## Module 2 — Hydraulic & Multi-Cause Ensemble (`hydraulic-ensemble-v2.0`, 2.9 MB)

- **Model:** 5-class physics-augmented 3-family ensemble (`LGBM 0.45 + HistGB 0.35 + ExtraTrees 0.20`) over 23 baseline-relative water-balance, pressure, feed-degradation, and work-order features.

| Split | Accuracy | Macro F1 |
|---|---:|---:|
| **In-Dist Test (n=10,000)** | **0.9866** | **0.9260** |
| **Hard OOD Stress-Test (n=6,000)** | **0.8910** | **0.7353** |

---

## Module 3 — Multilingual Citizen Report NLP Ensemble (`nlp-multilingual-ensemble-v2.0`, 3.8 MB)

- **Model:** Pure distributional Word (1–3) + Char-WB (2–5) TF-IDF + 3-model soft-voting ensemble (`Calibrated LinearSVC 0.45 + LogisticRegression 0.35 + Calibrated SGD 0.20`).
- **Sources:** `DS-06` BanglaPSG Water (`971` authentic Bangladeshi Bangla grievances), curated Bangla/English/Banglish utility phrasing (`204`), deduplicated `DS-12` NYC DEP water descriptors (`14`).
- **Leakage Verification:** `train_test_exact_text_overlap = 0`, `official_datapack_text_overlap = 0`, zero weak-label keyword features.
- **Classification (Zero-Leakage Group-Split Test, n=299):** Accuracy **`0.7960`**, Macro F1 **`0.6689`** (`water_quality_or_other` `0.8894`, `low_pressure` `0.6875`, `no_water` `0.6067`, `suspected_leak` `0.4918`).
- **60-Pair Hard Duplicate Detection Benchmark (24 tune / 36 held-out eval, tuned threshold `0.440`):** Precision **`0.9444`**, Recall **`0.9444`**, **F1 `0.9444`**, **False-Positive Merge Rate `5.56%`** (down from `16.67%`).

---

## Module 4 — Impact & Crew Prioritization (`impact-scipy-optimizer-v1.0`) & Fusion Ablation Audit

- Multi-criteria impact scoring + SciPy `linear_sum_assignment` over shift, zone, skill, and capacity constraints + deterministic greedy fallback.
- Automated **6-Scenario Fusion Ablation Audit** (`reports/model_evaluation.json` → `fusion_ablation_audit`) re-verified across Baseline + Official Scenarios A–E with all `v2.0` ensemble artifacts.
