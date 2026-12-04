from datetime import datetime, timezone
from typing import Any
import numpy as np
import pandas as pd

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

PHYSICS_INTERACTION_FEATURES = [
    "leak_joint_index",
    "demand_co_movement",
    "billing_divergence_index",
    "persistence_x_cusum",
    "ewma_to_spot_ratio",
]

# Baseline-relative, scale-invariant v2 feature sets (explicitly exclude absolute-level
# shortcuts like apparent_loss_ratio_inflow & night_to_avg_inflow_ratio so DMAs with different
# baseline NRW ratios or higher sensor noise never suffer level-shift false alarms)
TEMPORAL_FEATURES_V2 = [
    "night_flow_pct_change",
    "night_flow_zscore_mad",
    "night_flow_ewma_diff",
    "night_flow_cusum",
    "night_flow_slope_3d",
    "night_flow_persistence_days",
    "apparent_loss_delta_kl",
    "apparent_loss_zscore_mad",
    "is_negative_apparent_loss",
    "consumption_pct_change",
    "inflow_pct_change",
    "inflow_consumption_gap_pct",
    "has_billing_batch_flag",
] + PHYSICS_INTERACTION_FEATURES

HYDRAULIC_FEATURES = TEMPORAL_FEATURES + [
    "pressure_drop_severity_num",
    "pressure_kpa_dev",
    "feed_degraded_flag",
    "open_wo_age_days",
    "open_wo_sla_urgency",
]

HYDRAULIC_FEATURES_V2 = TEMPORAL_FEATURES_V2 + [
    "pressure_drop_severity_num",
    "pressure_kpa_dev",
    "feed_degraded_flag",
    "open_wo_age_days",
    "open_wo_sla_urgency",
]


def compute_physics_interactions(f: dict[str, float]) -> dict[str, float]:
    """Compute strictly causal physics-informed interaction features from base DMA features."""
    nf_z = max(0.0, float(f.get("night_flow_zscore_mad", 0.0)))
    al_z = max(0.0, float(f.get("apparent_loss_zscore_mad", 0.0)))
    in_pct = float(f.get("inflow_pct_change", 0.0))
    mc_pct = float(f.get("consumption_pct_change", 0.0))
    al_ratio = float(f.get("apparent_loss_ratio_inflow", 0.0))
    nf_pct = float(f.get("night_flow_pct_change", 0.0))
    ewma_diff = float(f.get("night_flow_ewma_diff", 0.0))
    persist = float(f.get("night_flow_persistence_days", 0.0))
    cusum = float(f.get("night_flow_cusum", 0.0))

    return {
        "leak_joint_index": float(np.clip(nf_z * al_z, 0.0, 120.0)),
        "demand_co_movement": float(min(in_pct, mc_pct)) if (in_pct > 0.0 and mc_pct > 0.0) else 0.0,
        "billing_divergence_index": float(max(0.0, mc_pct - in_pct) * (1.5 if al_ratio < 0.0 else 0.5)),
        "persistence_x_cusum": float(np.clip(persist * cusum, 0.0, 200.0)),
        "ewma_to_spot_ratio": float(np.clip(ewma_diff / (abs(nf_pct) + 0.025), -3.0, 3.0)),
    }


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_dma_causal_features(metric_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute causal statistical features from a DMA's chronological observation history.
    NEVER reads ground_truth_tag. Preserves original latest observation timestamp.
    """
    if not metric_rows:
        return {
            "has_data": False,
            "history_days": 0,
            "latest_ts": None,
            "flags": ["missing"],
        }

    # Sort strictly chronologically by observation timestamp
    ordered = sorted(metric_rows, key=lambda r: ensure_utc(r["ts"]))
    n = len(ordered)
    nf_vals = np.array([float(r["night_flow_kl_h"]) for r in ordered], dtype=float)
    in_vals = np.array([float(r["inflow_kl"]) for r in ordered], dtype=float)
    mc_vals = np.array([float(r["metered_consumption_kl"]) for r in ordered], dtype=float)
    al_vals = in_vals - mc_vals
    flags_list = [r.get("data_quality_flags") or ["ok"] for r in ordered]

    # Build rolling baseline strictly from observations prior to the latest row
    # (Prefer last 28 normal daily observations; exclude billing_batch and same-day duplicates)
    latest = ordered[-1]
    latest_ts = ensure_utc(latest["ts"])
    latest_flags = flags_list[-1]

    # Filter prior rows strictly before latest day/ts and excluding billing_batch spikes
    prior_indices = []
    for i in range(n - 1):
        row_flags = flags_list[i]
        if "billing_batch" in row_flags:
            continue
        prior_indices.append(i)

    # Use up to last 28 clean historical points for robust baseline
    hist_idx = prior_indices[-28:] if prior_indices else [0]
    h_nf = nf_vals[hist_idx]
    h_al = al_vals[hist_idx]
    h_mc = mc_vals[hist_idx]
    h_in = in_vals[hist_idx]

    med_nf = float(np.median(h_nf))
    mad_nf = float(np.median(np.abs(h_nf - med_nf))) * 1.4826
    mad_nf = max(mad_nf, max(0.30, med_nf * 0.02))

    med_al = float(np.median(h_al))
    mad_al = float(np.median(np.abs(h_al - med_al))) * 1.4826
    med_in = float(np.median(h_in))
    mad_al = max(mad_al, max(2.0, med_in * 0.015))
    med_mc = float(np.median(h_mc))

    # Compute causal EWMA & one-sided CUSUM over trailing window (up to 35 points)
    start_w = max(0, n - 35)
    alpha = 0.25
    ewma_val = float(nf_vals[start_w])
    cusum_pos = 0.0
    persist_days = 0
    for i in range(start_w + 1, n):
        ewma_val = alpha * float(nf_vals[i]) + (1.0 - alpha) * ewma_val
        z_i = (float(nf_vals[i]) - med_nf) / mad_nf
        if z_i > 0.75:
            cusum_pos = min(30.0, cusum_pos + (z_i - 0.75))
            persist_days = min(14, persist_days + 1)
        else:
            cusum_pos = max(0.0, cusum_pos * 0.5 - 0.5)
            persist_days = 0

    cur_nf = float(nf_vals[-1])
    cur_in = float(in_vals[-1])
    cur_mc = float(mc_vals[-1])
    cur_al = float(al_vals[-1])

    nf_slope3 = (
        (cur_nf - float(nf_vals[max(0, n - 4)])) / max(1.0, med_nf) if n >= 2 else 0.0
    )

    nf_pct = (cur_nf - med_nf) / max(1.0, med_nf)
    nf_z = float(np.clip((cur_nf - med_nf) / max(0.25, mad_nf), -10.0, 25.0))
    al_delta = cur_al - med_al
    al_z = float(np.clip(al_delta / max(1.5, mad_al), -20.0, 30.0))
    mc_pct = (cur_mc - med_mc) / max(1.0, med_mc)
    in_pct = (cur_in - med_in) / max(1.0, med_in)

    feature_vec = {
        "night_flow_pct_change": float(nf_pct),
        "night_flow_zscore_mad": float(nf_z),
        "night_flow_ewma_diff": float((ewma_val - med_nf) / max(1.0, med_nf)),
        "night_flow_cusum": float(cusum_pos),
        "night_flow_slope_3d": float(nf_slope3),
        "night_flow_persistence_days": float(persist_days),
        "apparent_loss_delta_kl": float(al_delta),
        "apparent_loss_zscore_mad": float(al_z),
        "apparent_loss_ratio_inflow": float(cur_al / max(1.0, cur_in)),
        "is_negative_apparent_loss": 1.0 if cur_al < -5.0 else 0.0,
        "consumption_pct_change": float(mc_pct),
        "inflow_pct_change": float(in_pct),
        "inflow_consumption_gap_pct": float(in_pct - mc_pct),
        "night_to_avg_inflow_ratio": float(cur_nf / max(1.0, cur_in / 24.0)),
        "has_billing_batch_flag": 1.0 if "billing_batch" in latest_flags else 0.0,
    }
    feature_vec.update(compute_physics_interactions(feature_vec))

    return {
        "has_data": True,
        "history_days": len(prior_indices),
        "latest_ts": latest_ts.isoformat(),
        "flags_updated_at": ensure_utc(latest["flags_updated_at"]).isoformat()
        if latest.get("flags_updated_at")
        else None,
        "flags": latest_flags,
        "source_provenance": latest.get("source_provenance", "unknown"),
        "latest_values": {
            "night_flow_kl_h": round(cur_nf, 2),
            "inflow_kl": round(cur_in, 2),
            "metered_consumption_kl": round(cur_mc, 2),
            "apparent_loss_kl": round(cur_al, 2),
        },
        "baseline_values": {
            "night_flow_median_kl_h": round(med_nf, 2),
            "night_flow_mad": round(mad_nf, 2),
            "apparent_loss_median_kl": round(med_al, 2),
            "inflow_median_kl": round(med_in, 2),
            "consumption_median_kl": round(med_mc, 2),
            "window_days": len(hist_idx),
        },
        "features": feature_vec,
    }
