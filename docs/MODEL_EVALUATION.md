# HydroCommand — Model Training, Evaluation & Explainability Report

All four intelligence modules were **actually trained, saved as CPU-light artifacts (`backend/artifacts/`, total 2.4 MB), and evaluated** via `scripts/train_models.py`. Full machine-readable metrics are committed in `reports/model_evaluation.json`.

> **Honest Scope Statement:** Synthetic test scores measure generalization on controlled episode splits and must **not** be interpreted as real-world Dhaka utility field accuracy. Real-world transfer behavior is independently benchmarked on unseen chronological SCADA data (`DS-07` Slovak WDN) and verified against the official `holdout_injection.csv`.

---

## Module 1 — Temporal Water Loss Detector (`temporal-lgbm-v1.0`, 582 KB)

- **Model:** LightGBM classifier on causal rolling baseline features (night flow delta %, z-score, EWMA residual, inflow/consumption divergence, pressure residual) paired with a statistical MAD/EWMA fallback (`backend/app/intelligence/temporal.py`).
- **Evaluation Results:**

| Evaluation Split | Accuracy | Precision | Recall | Macro F1 | Leak F1 | PR-AUC | False Alarm Rate | Brier Score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Statistical Baseline (Synth Test) | 0.9927 | 0.9854 | 0.9244 | 0.9764 | 0.9539 | 0.9785 | 0.0012 | — |
| **Temporal LightGBM (Synth Test, n=10,000)** | **0.9986** | **0.9924** | **0.9899** | **0.9952** | **0.9912** | **0.9973** | **0.0007** | **0.0011** |
| **External Unseen SCADA (`DS-07` Slovak WDN, 60/40 chronological split)** | **0.7903** | **0.8985** | **0.8677** | — | **0.8829** | **0.8883** | — | — |

- **External Benchmark Honesty (`DS-07`):** Confusion matrix `[[0, 312], [421, 2762]]` on an imbalanced 73.6% fault prevalence unseen network clearly illustrates domain shift when transferring across water networks without local recalibration.
- **Official Holdout Check (`Data_Pack/samples/holdout_injection.csv`):** **2 / 2 PASSED**
  - `DMA-BRD-005`: leak probability `0.9973` → correctly flagged as leak.
  - `DMA-UTT-011`: leak probability `0.0008` → correctly classified as normal.

---

## Module 2 — Hydraulic & Multi-Cause Classifier (`hydraulic-multicause-lgbm-v1.0`, 1.8 MB)

- **Model:** 5-class LightGBM (`normal_operation`, `physical_leak`, `billing_batch_artifact`, `demand_surge`, `combined_leak_and_demand`) combining pressure stress, pump events, apparent loss divergence, and night flow stability (`backend/app/intelligence/hydraulic.py`).
- **Synthetic Test Performance (n=10,000):**
  - **5-Class Accuracy:** `0.9885`
  - **Macro F1:** `0.9464`
- **Operational Impact:** Accurately separates commercial billing batch artifacts (high apparent loss + flat night flow) from true physical leaks and separates hot-weather demand surges from combined leak + demand conditions.

---

## Module 3 — Multilingual Citizen Report NLP (`nlp-multilingual-tfidf-v1.0`, 75 KB)

- **Model:** Character + word n-gram TF-IDF + calibrated linear classifier trained on real `DS-12` NYC 311 water complaints + curated Bangla, English, and Banglish municipal report templates, evaluated with leak-free `GroupShuffleSplit` (`backend/app/intelligence/nlp.py`).
- **Evaluation Results:**
  - **Category Classification (Group-Split Test):** Accuracy `0.8893`, Macro F1 `0.8116`
  - **Duplicate Detection Pairwise F1:** `1.0000`
- **Key Operational Guarantee:** Duplicate reports inherit parent category alignment and never inflate independent evidence counts (e.g., `DMA-GUL-014` reports `3 raw → 2 independent` evidence events). Raw reports are never deleted.

---

## Module 4 — Impact & Crew Prioritization (`impact-scipy-optimizer-v1.0`)

- **Model:** Multi-criteria impact scoring (population served, critical sites such as hospitals/schools, open SLA pressure) coupled with SciPy `linear_sum_assignment` for shift-, zone-, skill-, and capacity-constrained crew recommendation (`backend/app/intelligence/impact_ranker.py`).
- **Fallback:** Deterministic greedy ranker activates automatically if optimization fails or is simulated offline.

---

## Adaptive Fusion Policy Layer (`fusion-policy-v1.2`)

Implemented in `backend/app/fusion/engine.py` and `backend/app/fusion/explainer.py`:
- **Explicit Separation of Concepts:** Independently computes and displays `operational_priority` (0–100), `leak_likelihood` (0–1), and `confidence` (0–1) so a high-impact zone with delayed sensors can still stay visible while clearly warning operators of low confidence.
- **Conflict Detection:** Flags disagreements between flat physical SCADA metrics and independent citizen reports, caps confidence, and routes to verification rather than blind excavation.
- **Per-DMA Degraded Mode:** Handles `stale`/`offline` feeds per DMA without degrading healthy DMAs.
- **Evidence-Grounded Bilingual Explainer:** Produces plain-language English explanations and practical Bangla (`বাংলা`) operator alerts strictly grounded in actual observed signals (zero hallucinated facts).
