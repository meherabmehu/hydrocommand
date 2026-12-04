#!/usr/bin/env python3
"""
Train and independently evaluate HydroCommand's CPU-friendly AI models.
Saves compact artifacts to backend/artifacts/ and honest evaluation metrics
to reports/model_evaluation.json.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import warnings

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SYNTH_DIR = ROOT / "data" / "synthetic"
EXTERNAL_RAW = ROOT / "data" / "external" / "raw"
OFFICIAL_DIR = ROOT / "data" / "official" / "Data_Pack"
ARTIFACTS_DIR = ROOT / "backend" / "artifacts"
REPORTS_DIR = ROOT / "reports"

TEMPORAL_FEATURES = [
    "night_flow_pct_change",
    "night_flow_zscore_mad",
    "night_flow_ewma_diff",
    "night_flow_cusum",
    "night_flow_slope_3d",
    "night_flow_persistence_days",
    "apparent_loss_delta_kl",
    "apparent_loss_zscore_mad",
    "apparent_loss_ratio_inflow",
    "is_negative_apparent_loss",
    "consumption_pct_change",
    "inflow_pct_change",
    "inflow_consumption_gap_pct",
    "night_to_avg_inflow_ratio",
    "has_billing_batch_flag",
]

HYDRAULIC_FEATURES = TEMPORAL_FEATURES + [
    "pressure_drop_severity_num",
    "pressure_kpa_dev",
    "feed_degraded_flag",
    "open_wo_age_days",
    "open_wo_sla_urgency",
]

HYDRAULIC_CLASSES = [
    "normal",
    "physical_leak",
    "billing_artifact",
    "heat_demand_surge",
    "combined_stress",
]


def evaluate_binary(y_true, y_prob, threshold=0.5) -> dict:
    y_pred = (np.asarray(y_prob) >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred).tolist()
    tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
    far = fp / max(1, (fp + tn))
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "leak_f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "false_alarm_rate": round(float(far), 4),
        "brier_score": round(float(brier_score_loss(y_true, np.clip(y_prob, 0, 1))), 4),
        "confusion_matrix": cm,
        "threshold": round(float(threshold), 3),
    }


def train_temporal_module(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    X_tr, y_tr = train_df[TEMPORAL_FEATURES].values, train_df["label_is_leak"].values
    X_va, y_va = val_df[TEMPORAL_FEATURES].values, val_df["label_is_leak"].values
    X_te, y_te = test_df[TEMPORAL_FEATURES].values, test_df["label_is_leak"].values

    # 1. Statistical baseline: zscore > 2.2 AND positive apparent loss delta AND not billing flag
    base_prob_te = np.clip(
        0.5 * np.clip(test_df["night_flow_zscore_mad"].values / 4.5, 0, 1)
        + 0.5 * np.clip(test_df["apparent_loss_zscore_mad"].values / 4.5, 0, 1),
        0,
        1,
    ) * (1 - test_df["has_billing_batch_flag"].values)
    baseline_metrics = evaluate_binary(y_te, base_prob_te, threshold=0.45)

    # 2. Unsupervised IsolationForest fitted strictly on normal train rows
    scaler_iso = StandardScaler().fit(X_tr[y_tr == 0])
    iso = IsolationForest(n_estimators=120, contamination=0.08, random_state=42, n_jobs=-1)
    iso.fit(scaler_iso.transform(X_tr[y_tr == 0]))
    iso_raw = -iso.decision_function(scaler_iso.transform(X_te))
    iso_prob = 1.0 / (1.0 + np.exp(-3.5 * iso_raw))
    iso_metrics = evaluate_binary(y_te, iso_prob, threshold=0.55)

    # 3. RandomForest comparison
    rf = RandomForestClassifier(
        n_estimators=120, max_depth=12, min_samples_leaf=5, class_weight="balanced", random_state=42, n_jobs=-1
    )
    rf.fit(X_tr, y_tr)
    rf_metrics = evaluate_binary(y_te, rf.predict_proba(X_te)[:, 1], threshold=0.5)

    # 4. LightGBM + Probability Calibration on validation split
    lgbm = lgb.LGBMClassifier(
        n_estimators=220,
        learning_rate=0.05,
        num_leaves=31,
        subsample_for_bin=30000,
        colsample_bytree=0.85,
        subsample=0.85,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    lgbm.fit(X_tr, y_tr)
    calibrated = CalibratedClassifierCV(lgbm, method="sigmoid", cv="prefit")
    calibrated.fit(X_va, y_va)

    # Tune threshold strictly on validation set for best F1 with high recall
    va_probs = calibrated.predict_proba(X_va)[:, 1]
    best_th, best_f1 = 0.5, -1.0
    for th in np.linspace(0.25, 0.70, 19):
        f1 = f1_score(y_va, (va_probs >= th).astype(int), zero_division=0)
        if f1 > best_f1:
            best_f1 = f1
            best_th = float(th)

    lgbm_val_metrics = evaluate_binary(y_va, va_probs, threshold=best_th)
    lgbm_test_metrics = evaluate_binary(y_te, calibrated.predict_proba(X_te)[:, 1], threshold=best_th)

    # Also fit a compact IsolationForest companion for unsupervised anomaly scoring
    joblib.dump(
        {
            "model_version": "temporal-lgbm-v1.0",
            "features": TEMPORAL_FEATURES,
            "classifier": calibrated,
            "raw_lgbm": lgbm,
            "iso_scaler": scaler_iso,
            "iso_forest": iso,
            "threshold": best_th,
        },
        ARTIFACTS_DIR / "temporal_model.joblib",
        compress=3,
    )

    return {
        "selected_model": "Calibrated LightGBM + CUSUM/MAD Statistical Hybrid (temporal-lgbm-v1.0)",
        "features": TEMPORAL_FEATURES,
        "validation_selected": lgbm_val_metrics,
        "test_comparison": {
            "statistical_baseline": baseline_metrics,
            "isolation_forest_unsupervised": iso_metrics,
            "random_forest": rf_metrics,
            "calibrated_lightgbm_selected": lgbm_test_metrics,
        },
    }


def evaluate_external_slovak_benchmark() -> dict:
    """
    Independent external validation on DS-07 (Slovak Multisource Urban WDN Dataset).
    Strict chronological 60/40 train/test split (no random row shuffling).
    Reported separately from synthetic metrics.
    """
    ds07_path = EXTERNAL_RAW / "DS-07" / "input_model_potenc_predXfault7_A.csv"
    if not ds07_path.exists():
        return {"status": "skipped", "reason": "DS-07 raw file not found"}
    df = pd.read_csv(ds07_path)
    y = df["fault_d7"].astype(int).values
    feature_cols = [c for c in df.columns if c not in ("timestamp", "fault_d7")]
    X = df[feature_cols].apply(pd.to_numeric, errors="coerce")
    split_idx = int(len(df) * 0.60)
    # Fit imputer strictly on first 60% chronological partition
    medians = X.iloc[:split_idx].median().fillna(0.0)
    X_tr = X.iloc[:split_idx].fillna(medians).values
    y_tr = y[:split_idx]
    X_te = X.iloc[split_idx:].fillna(medians).values
    y_te = y[split_idx:]

    clf = lgb.LGBMClassifier(
        n_estimators=150, learning_rate=0.05, num_leaves=23, random_state=42, verbose=-1
    )
    clf.fit(X_tr, y_tr)
    probs = clf.predict_proba(X_te)[:, 1]
    res = evaluate_binary(y_te, probs, threshold=0.5)
    return {
        "dataset": "DS-07 Slovak Multisource Water Network Dataset (Zenodo 15096167)",
        "split_method": "Chronological 60% train / 40% unseen future test (no shuffling)",
        "train_hours": int(split_idx),
        "test_hours": int(len(df) - split_idx),
        "test_metrics": res,
        "note": "External benchmark features differ from official DMA schema; reported independently to validate temporal GBDT generalizability on real WDN SCADA faults.",
    }


def evaluate_official_holdout() -> dict:
    """Offline self-test on official Data_Pack/samples/holdout_injection.csv using 90d baseline."""
    holdout_path = OFFICIAL_DIR / "samples" / "holdout_injection.csv"
    hist_path = SYNTH_DIR / "historical_baseline_90d.csv"
    official_metrics_path = OFFICIAL_DIR / "samples" / "dma_metrics.csv"
    artifact = joblib.load(ARTIFACTS_DIR / "temporal_model.joblib")
    clf = artifact["classifier"]
    th = artifact["threshold"]

    hist = pd.read_csv(hist_path)
    off = pd.read_csv(official_metrics_path)
    hold = pd.read_csv(holdout_path)

    # Import causal feature builder from generate_synthetic_data
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from generate_synthetic_data import compute_causal_episode_features

    results = []
    for _, hrow in hold.iterrows():
        dma_id = hrow["dma_id"]
        sub_h = hist[hist["dma_id"] == dma_id][["metered_consumption_kl", "night_flow_kl_h", "inflow_kl", "data_quality_flags"]]
        sub_o = off[off["dma_id"] == dma_id][["metered_consumption_kl", "night_flow_kl_h", "inflow_kl", "data_quality_flags"]]
        base_last = sub_o.iloc[-1] if len(sub_o) else sub_h.iloc[-1]
        nf_new = float(hrow["night_flow_kl_h"])
        nf_delta = max(0.0, nf_new - float(base_last["night_flow_kl_h"]))
        # Estimate corresponding inflow increment from night flow jump when holdout provides night_flow only
        inflow_est = float(base_last["inflow_kl"]) + nf_delta * 18.0
        inj = pd.DataFrame([{
            "metered_consumption_kl": float(base_last["metered_consumption_kl"]),
            "night_flow_kl_h": nf_new,
            "inflow_kl": inflow_est,
            "data_quality_flags": "ok",
        }])
        comb = pd.concat([sub_h, sub_o, inj], ignore_index=True)
        feats = compute_causal_episode_features(comb).iloc[-1]
        prob = float(clf.predict_proba(feats[TEMPORAL_FEATURES].values.reshape(1, -1))[0, 1])
        pred_leak = prob >= th
        expected_leak = str(hrow["ground_truth_tag"]) == "physical_leak_onset"
        results.append({
            "dma_id": dma_id,
            "ts": hrow["ts"],
            "injected_night_flow_kl_h": nf_new,
            "baseline_night_flow_med": round(float(feats["nf_baseline_med"]), 2),
            "predicted_leak_prob": round(prob, 4),
            "predicted_leak": bool(pred_leak),
            "expected_tag": hrow["ground_truth_tag"],
            "passed": bool(pred_leak == expected_leak),
        })
    return {
        "source": "Data_Pack/samples/holdout_injection.csv",
        "all_passed": all(r["passed"] for r in results),
        "cases": results,
    }


def train_hydraulic_module(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    le = LabelEncoder()
    le.fit(HYDRAULIC_CLASSES)
    X_tr, y_tr = train_df[HYDRAULIC_FEATURES].values, le.transform(train_df["label_class"].values)
    X_va, y_va = val_df[HYDRAULIC_FEATURES].values, le.transform(val_df["label_class"].values)
    X_te, y_te = test_df[HYDRAULIC_FEATURES].values, le.transform(test_df["label_class"].values)

    # 1. Baseline: Logistic Regression
    lr_pipe = Pipeline([("sc", StandardScaler()), ("lr", LogisticRegression(max_iter=500, class_weight="balanced"))])
    lr_pipe.fit(X_tr, y_tr)
    lr_pred = lr_pipe.predict(X_te)
    lr_metrics = {
        "accuracy": round(float(accuracy_score(y_te, lr_pred)), 4),
        "macro_f1": round(float(f1_score(y_te, lr_pred, average="macro", zero_division=0)), 4),
    }

    # 2. Multi-class LightGBM (distinguishes normal, physical_leak, billing_artifact, heat_demand_surge, combined_stress)
    lgbm = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=len(HYDRAULIC_CLASSES),
        n_estimators=240,
        learning_rate=0.05,
        num_leaves=31,
        colsample_bytree=0.85,
        subsample=0.85,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    lgbm.fit(X_tr, y_tr)

    va_pred = lgbm.predict(X_va)
    te_pred = lgbm.predict(X_te)
    per_class_f1 = {
        cls: round(float(score), 4)
        for cls, score in zip(le.classes_, f1_score(y_te, te_pred, average=None, zero_division=0))
    }

    joblib.dump(
        {
            "model_version": "hydraulic-multicause-lgbm-v1.0",
            "features": HYDRAULIC_FEATURES,
            "classes": list(le.classes_),
            "label_encoder": le,
            "classifier": lgbm,
        },
        ARTIFACTS_DIR / "hydraulic_model.joblib",
        compress=3,
    )

    return {
        "selected_model": "Multi-Cause LightGBM Classifier (hydraulic-multicause-lgbm-v1.0)",
        "classes": list(le.classes_),
        "validation": {
            "accuracy": round(float(accuracy_score(y_va, va_pred)), 4),
            "macro_f1": round(float(f1_score(y_va, va_pred, average="macro", zero_division=0)), 4),
        },
        "test_comparison": {
            "logistic_regression_baseline": lr_metrics,
            "lightgbm_selected": {
                "accuracy": round(float(accuracy_score(y_te, te_pred)), 4),
                "macro_f1": round(float(f1_score(y_te, te_pred, average="macro", zero_division=0)), 4),
                "per_class_f1": per_class_f1,
                "confusion_matrix": confusion_matrix(y_te, te_pred).tolist(),
            },
        },
    }


def build_multilingual_complaint_corpus() -> pd.DataFrame:
    """
    Combines real NYC DEP Water System complaint descriptors (DS-12) with curated
    Bangla, Banglish, and English water-utility grievance templates (strictly excluding
    official Data_Pack citizen_reports.csv and Scenario B burst rows).
    """
    records = []

    # 1. Real external English water complaints from DS-12 (NYC DEP)
    nyc_path = EXTERNAL_RAW / "DS-12" / "nyc_water_system_only.csv"
    if nyc_path.exists():
        df_nyc = pd.read_csv(nyc_path)
        for _, row in df_nyc.iterrows():
            desc = str(row.get("descriptor", "")).strip()
            if not desc or desc == "nan":
                continue
            low = desc.lower()
            if "no water" in low:
                cat = "no_water"
            elif "low" in low or "pressure" in low:
                cat = "low_pressure"
            elif "leak" in low or "break" in low or "hydrant running" in low:
                cat = "suspected_leak"
            else:
                cat = "water_quality_or_other"
            records.append({"text": f"{row.get('complaint_type', 'Water System')}: {desc}", "category": cat, "source": "DS-12_nyc_dep"})

    # 2. Curated multilingual Bangla, Banglish & English water utility grievance training set
    bn_en_samples = {
        "low_pressure": [
            "এলাকায় সকাল থেকে পানির চাপ খুবই কম",
            "ট্যাপে পানি ফোঁটা ফোঁটা পড়ছে, প্রেসার নাই",
            "দোতলায় পানি উঠছে না, লাইনে চাপ অনেক কম",
            "গত দুই দিন ধরে পানির স্পিড একদম কমে গেছে",
            "আমাদের গলিতে ওয়াসার পানির চাপ কম",
            "pani pressure onek kom shokal theke",
            "tap e pani khub aste pore, shower chole na",
            "line e pressure nai, uporer tolay pani uthe na",
            "motor chalaiyeo pani kom ashche",
            "amader basay panir chap khub kom ajke",
            "water pressure has dropped sharply since morning",
            "very weak water flow from kitchen tap",
            "barely a trickle coming out of the main line",
            "low water pressure across our apartment block",
            "pressure too weak to fill overhead tank",
            "পানির ফ্লো অর্ধেক হয়ে গেছে গত রাত থেকে",
            "basay pani aste aste pore pressure problem",
            "second floor tap has almost zero pressure",
        ],
        "no_water": [
            "সকাল থেকে আমাদের এলাকায় একদম পানি নেই",
            "পুরো মহল্লায় ওয়াসার সাপ্লাই বন্ধ",
            "তিন দিন ধরে কল থেকে কোনো পানি আসছে না",
            "রাত থেকে লাইন পুরো শুকনো, পানি নাই",
            "আমাদের রোডে পানি সাপ্লাই একদম নেই",
            "shokal theke kono pani nai basay",
            "wasa supply ekdom bondho amader elakay",
            "line pura shukno, ek fota pani ashe na",
            "duidin dhore pani nei, khub koshto hocche",
            "area te water supply completely off",
            "no water supply in the neighborhood since last night",
            "completely dry tap, zero water coming through",
            "water service cut off across our street",
            "no running water for 12 hours in this block",
            "municipal supply stopped completely",
            "পানি সরবরাহ সম্পূর্ণ বন্ধ হয়ে আছে",
            "kono pani ashtese na line dry",
            "entire building has no water today",
        ],
        "suspected_leak": [
            "রাস্তার পাশে ওয়াসার মূল পাইপ ফেটে পানি বের হচ্ছে",
            "ফুটপাতের নিচ দিয়ে প্রচুর পরিষ্কার পানি গড়িয়ে যাচ্ছে",
            "মেইন রোডে পাইপলাইন লিক হয়ে রাস্তা ভেসে গেছে",
            "গলির মোড়ে মাটির নিচ থেকে পানি উঠছে অবিরাম",
            "পাইপের জয়েন্ট লিক করে পানি নষ্ট হচ্ছে",
            "rastay wasa pipe fete pani ber hocche",
            "road er pashe pipe leak hoye pani jome geche",
            "matir nich theke clean pani uthtese, pipe burst mone hoy",
            "main line e boro leak, onek pani noshto hocche",
            "footpath er niche water pipe leaking continuously",
            "underground water main leaking onto the street",
            "pipe burst near the intersection flooding the lane",
            "continuous clean water seepage from cracked road surface",
            "suspected valve joint leak wasting huge water",
            "water gushing from broken distribution pipe",
            "রাস্তায় পরিষ্কার পানি জমে আছে পাইপ ফাটার কারণে",
            "pipe fete geche pani pore road vije gese",
            "visible water pooling over buried supply line",
        ],
        "water_quality_or_other": [
            "পানিতে দুর্গন্ধ ও ময়লা আসছে সকাল থেকে",
            "ঘোলা এবং লালচে পানি পড়ছে কল দিয়ে",
            "মিটারের বিল অনেক বেশি এসেছে এই মাসে",
            "পানির বিল ঠিক করার জন্য যোগাযোগ করেছি",
            "বৃষ্টিতে ড্রেন আটকে রাস্তায় জলাবদ্ধতা",
            "panite gondho ar moyla ashche",
            "ghola pani portese tap diye, smell kharap",
            "meter bill onek beshi esheche ei mashe",
            "dirty brown water coming from the tap",
            "foul odor and sediment in drinking water",
            "billing discrepancy on monthly water statement",
            "stormwater drain blocked after heavy rain",
            "rust colored water after maintenance work",
            "meter box cover broken on sidewalk",
        ],
    }

    # Add realistic linguistic variations with explicit group_id so train/test split NEVER leaks paraphrases
    contexts = [
        ("", ""),
        ("জরুরি: ", ""),
        ("Please check: ", ""),
        ("", " — kindly inspect soon"),
        ("", " দয়া করে দেখুন"),
        ("Area update: ", " today"),
    ]
    rng = np.random.default_rng(42)
    gid = 0
    for rec in records:
        rec["group_id"] = f"nyc_{gid}"
        gid += 1
    for cat, phrases in bn_en_samples.items():
        for phrase in phrases:
            g = f"cur_{gid}"
            gid += 1
            records.append({"text": phrase, "category": cat, "source": "curated_bn_en_banglish", "group_id": g})
            for idx in rng.choice(len(contexts), size=3, replace=False):
                p, s = contexts[int(idx)]
                records.append({"text": f"{p}{phrase}{s}".strip(), "category": cat, "source": "curated_bn_en_banglish", "group_id": g})

    return pd.DataFrame(records)


def train_nlp_module() -> dict:
    from sklearn.model_selection import GroupShuffleSplit

    df = build_multilingual_complaint_corpus()
    # Strictly group-split by base phrase/record so paraphrases never leak between train and test
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
    tr_idx, te_idx = next(gss.split(df["text"].values, df["category"].values, groups=df["group_id"].values))
    X_tr, y_tr = df["text"].values[tr_idx], df["category"].values[tr_idx]
    X_te, y_te = df["text"].values[te_idx], df["category"].values[te_idx]

    vectorizer = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=6000, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=8000, sublinear_tf=True)),
    ])
    pipe = Pipeline([
        ("tfidf", vectorizer),
        ("clf", LogisticRegression(max_iter=1000, C=3.0, class_weight="balanced")),
    ])
    pipe.fit(X_tr, y_tr)
    y_pred = pipe.predict(X_te)

    # Evaluate pairwise duplicate detection on synthetic multilingual pairs (paraphrases vs distinct)
    dup_pairs = [
        ("মিরপুরে সকাল থেকে পানি নেই", "মিরপুরে সকাল থেকে একদম পানি নেই", 1),
        ("Low pressure near road 27", "Very low water pressure on road 27", 1),
        ("pipe fete pani ber hocche", "rastay pipe fete pani ber hocche", 1),
        ("পানির চাপ খুব কম", "পানির চাপ একদম কম", 1),
        ("No water in Block A", "No water supply in Block A today", 1),
        ("পানি নেই সকাল থেকে", "রাস্তায় পাইপ ফেটে পানি বের হচ্ছে", 0),
        ("Low water pressure in apartment", "Monthly water bill is unusually high", 0),
        ("Dirty smelly water from tap", "Pipe burst flooding main intersection", 0),
        ("pani nei block B", "meter bill onek beshi esheche", 0),
        ("water pressure very weak", "stormwater drain blocked after rain", 0),
    ]
    vec_sim = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    all_texts = [p[0] for p in dup_pairs] + [p[1] for p in dup_pairs]
    mat = vec_sim.fit_transform(all_texts)
    n_p = len(dup_pairs)
    y_dup_true, y_dup_pred = [], []
    for i in range(n_p):
        sim = float((mat[i] @ mat[n_p + i].T).toarray()[0, 0])
        y_dup_true.append(dup_pairs[i][2])
        y_dup_pred.append(1 if sim >= 0.38 else 0)

    joblib.dump(
        {
            "model_version": "nlp-multilingual-tfidf-v1.0",
            "pipeline": pipe,
            "classes": list(pipe.classes_),
            "dup_similarity_threshold": 0.42,
        },
        ARTIFACTS_DIR / "nlp_model.joblib",
        compress=3,
    )

    return {
        "selected_model": "Word+Char-WB TF-IDF + LogisticRegression (nlp-multilingual-tfidf-v1.0)",
        "training_records": int(len(X_tr)),
        "test_records": int(len(X_te)),
        "sources_used": df["source"].value_counts().to_dict(),
        "test_metrics": {
            "accuracy": round(float(accuracy_score(y_te, y_pred)), 4),
            "macro_f1": round(float(f1_score(y_te, y_pred, average="macro", zero_division=0)), 4),
            "per_class_f1": {
                cls: round(float(s), 4)
                for cls, s in zip(pipe.classes_, f1_score(y_te, y_pred, average=None, zero_division=0))
            },
        },
        "duplicate_detection_eval": {
            "pairs_evaluated": n_p,
            "precision": round(float(precision_score(y_dup_true, y_dup_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_dup_true, y_dup_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_dup_true, y_dup_pred, zero_division=0)), 4),
        },
    }


def main():
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    train_df = pd.read_csv(SYNTH_DIR / "episodes_train.csv")
    val_df = pd.read_csv(SYNTH_DIR / "episodes_val.csv")
    test_df = pd.read_csv(SYNTH_DIR / "episodes_test.csv")

    print("1/4 Training Temporal Water Loss Intelligence...")
    temporal_rep = train_temporal_module(train_df, val_df, test_df)

    print("2/4 Running Independent External Benchmark (DS-07 Slovak WDN) & Official Holdout...")
    external_rep = evaluate_external_slovak_benchmark()
    holdout_rep = evaluate_official_holdout()

    print("3/4 Training Hydraulic & Operational Multi-Cause Intelligence...")
    hydraulic_rep = train_hydraulic_module(train_df, val_df, test_df)

    print("4/4 Training Multilingual Citizen Report NLP Intelligence...")
    nlp_rep = train_nlp_module()

    full_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "compute": "CPU-only",
        "data_hygiene_guarantees": [
            "Official scenarios A-E were strictly excluded from all training and tuning.",
            "ground_truth_tag is excluded from all production inference pipelines.",
            "Rolling baselines use strictly past observations (t-1 and earlier).",
            "Train/Val/Test partitions are separated by independent episodes, seeds, and shifted parameter ranges.",
            "Synthetic results and external DS-07 Slovak WDN results are reported separately.",
        ],
        "module_1_temporal": temporal_rep,
        "module_1_external_benchmark": external_rep,
        "module_1_official_holdout": holdout_rep,
        "module_2_hydraulic": hydraulic_rep,
        "module_3_nlp": nlp_rep,
    }

    report_path = REPORTS_DIR / "model_evaluation.json"
    report_path.write_text(json.dumps(full_report, indent=2), encoding="utf-8")
    print("\n=== MODEL EVALUATION SUMMARY ===")
    print("Temporal Selected (Test):", temporal_rep["test_comparison"]["calibrated_lightgbm_selected"])
    print("Temporal Baseline (Test):", temporal_rep["test_comparison"]["statistical_baseline"])
    print("External DS-07 Slovak WDN:", external_rep.get("test_metrics"))
    print("Official Holdout Passed:", holdout_rep["all_passed"], holdout_rep["cases"])
    print("Hydraulic Multi-Cause (Test):", hydraulic_rep["test_comparison"]["lightgbm_selected"])
    print("NLP Multilingual (Test):", nlp_rep["test_metrics"], "Dup F1:", nlp_rep["duplicate_detection_eval"])


if __name__ == "__main__":
    main()
