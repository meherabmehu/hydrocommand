from pathlib import Path
from typing import Any, Optional
import joblib
import numpy as np

from app.core.config import get_settings
from app.intelligence.features import TEMPORAL_FEATURES


class TemporalIntelligence:
    """Module 1: Temporal Water Loss Intelligence (Calibrated LightGBM + CUSUM/MAD + IsoForest)."""

    def __init__(self, artifacts_dir: Optional[Path] = None):
        self.artifacts_dir = artifacts_dir or get_settings().artifacts_dir
        self.artifact = None
        self.model_version = "temporal-statistical-fallback-v1.0"
        self.load_error: Optional[str] = None
        self._load()

    def _load(self):
        path = self.artifacts_dir / "temporal_model.joblib"
        if path.exists():
            try:
                self.artifact = joblib.load(path)
                self.model_version = self.artifact.get("model_version", "temporal-lgbm-v1.0")
                self.load_error = None
            except Exception as exc:
                self.artifact = None
                self.load_error = str(exc)
        else:
            self.load_error = "Model artifact temporal_model.joblib not found"

    @property
    def is_model_available(self) -> bool:
        return self.artifact is not None

    def evaluate(self, causal_stats: dict[str, Any], force_unavailable: bool = False) -> dict[str, Any]:
        if force_unavailable:
            return {
                "role": "temporal_water_loss",
                "status": "unavailable",
                "fallback_used": True,
                "model_version": "role-unavailable",
                "leak_probability": None,
                "anomaly_score": None,
                "reliability": 0.0,
                "pattern": "unavailable",
                "evidence": ["Temporal intelligence service is currently unavailable (simulated outage)."],
            }

        if not causal_stats.get("has_data"):
            return {
                "role": "temporal_water_loss",
                "status": "no_data",
                "fallback_used": True,
                "model_version": "temporal-no-data",
                "leak_probability": 0.0,
                "anomaly_score": 0.0,
                "reliability": 0.15,
                "pattern": "insufficient_history",
                "evidence": ["No DMA metric observations available for temporal baseline."],
            }

        feats = causal_stats["features"]
        latest = causal_stats["latest_values"]
        base = causal_stats["baseline_values"]
        flags = causal_stats["flags"]
        hist_days = causal_stats["history_days"]

        feat_cols = self.artifact.get("features", TEMPORAL_FEATURES) if self.artifact else TEMPORAL_FEATURES
        x = np.array([[float(feats.get(col, 0.0)) for col in feat_cols]], dtype=float)

        fallback_used = False
        ensemble_std = 0.0
        member_probs: dict[str, float] = {}
        if self.artifact is not None and hist_days >= 5:
            clf = self.artifact["classifier"]
            iso = self.artifact["iso_forest"]
            iso_scaler = self.artifact["iso_scaler"]
            members = self.artifact.get("members")
            weights = self.artifact.get("member_weights")
            if members:
                raw_m_probs = [float(m.predict_proba(x)[0, 1]) for m in members.values()]
                member_probs = {k: round(v, 4) for k, v in zip(members.keys(), raw_m_probs)}
                w_arr = np.array(weights if weights else [1.0] * len(raw_m_probs), dtype=float)
                w_arr = w_arr / np.sum(w_arr)
                leak_prob = float(np.dot(w_arr, raw_m_probs))
                ensemble_std = round(float(np.std(raw_m_probs)), 4)
            else:
                leak_prob = float(clf.predict_proba(x)[0, 1])
            iso_raw = float(-iso.decision_function(iso_scaler.transform(x))[0])
            iso_score = float(1.0 / (1.0 + np.exp(-3.0 * iso_raw)))
            version = self.model_version
        else:
            fallback_used = True
            version = "temporal-statistical-fallback-v1.0"
            nf_sig = float(np.clip(feats["night_flow_zscore_mad"] / 4.5, 0.0, 1.0))
            al_sig = float(np.clip(feats["apparent_loss_zscore_mad"] / 4.5, 0.0, 1.0))
            cusum_sig = float(np.clip(feats["night_flow_cusum"] / 6.0, 0.0, 1.0))
            leak_prob = float(np.clip(0.45 * nf_sig + 0.35 * al_sig + 0.20 * cusum_sig, 0.0, 1.0))
            if feats["has_billing_batch_flag"] > 0.5 or feats["is_negative_apparent_loss"] > 0.5:
                leak_prob *= 0.15
            iso_score = leak_prob

        # Guard against negative apparent loss billing spikes inflating physical leak score
        is_billing = (
            feats["has_billing_batch_flag"] > 0.5
            or (feats["is_negative_apparent_loss"] > 0.5 and feats["night_flow_pct_change"] < 0.06)
        )
        is_heat = (
            feats["consumption_pct_change"] >= 0.06
            and feats["inflow_pct_change"] >= 0.06
            and abs(feats["inflow_consumption_gap_pct"]) < 0.05
            and feats["night_flow_pct_change"] < 0.06
        )

        if is_billing:
            pattern = "billing_batch_artifact"
            leak_prob = min(leak_prob, 0.12)
        elif leak_prob >= 0.45 and feats["consumption_pct_change"] >= 0.07:
            pattern = "combined_leak_and_demand"
        elif leak_prob >= 0.45:
            pattern = "persistent_physical_leak" if feats["night_flow_persistence_days"] >= 2 else "physical_leak_onset"
        elif is_heat:
            pattern = "heat_demand_surge"
        else:
            pattern = "normal_operation"

        # Reliability reflects historical baseline depth, data quality flags, and ensemble agreement
        reliability = 0.92 if hist_days >= 20 else (0.68 if hist_days >= 5 else 0.42)
        if fallback_used:
            reliability -= 0.15
        if ensemble_std > 0.12:
            reliability -= min(0.18, (ensemble_std - 0.12) * 0.65)
        if "stale" in flags:
            reliability -= 0.35
        if "estimated" in flags or "interpolated" in flags:
            reliability -= 0.15
        if "billing_batch" in flags:
            reliability = min(reliability, 0.72)
        reliability = round(float(np.clip(reliability, 0.15, 0.95)), 3)

        # Build strictly grounded evidence strings
        nf_pct_str = f"{feats['night_flow_pct_change'] * 100:+.1f}%"
        al_delta_str = f"{feats['apparent_loss_delta_kl']:+.1f} kL/day"
        evidence = [
            f"Night flow is {latest['night_flow_kl_h']} kL/h vs {base['night_flow_median_kl_h']} kL/h ({base['window_days']}d baseline, {nf_pct_str}, MAD-z={feats['night_flow_zscore_mad']:.2f}).",
            f"Apparent loss is {latest['apparent_loss_kl']} kL/day vs {base['apparent_loss_median_kl']} kL/day baseline ({al_delta_str}).",
        ]
        if feats["night_flow_persistence_days"] >= 2:
            evidence.append(
                f"Persistent night-flow uplift observed across {int(feats['night_flow_persistence_days'])} consecutive observations (CUSUM={feats['night_flow_cusum']:.2f})."
            )
        if is_billing:
            evidence.append(
                f"Metered consumption spiked ({feats['consumption_pct_change']*100:+.1f}%) while inflow stayed stable ({feats['inflow_pct_change']*100:+.1f}%), producing negative apparent loss ({latest['apparent_loss_kl']} kL/day) — signature of a billing-cycle artifact, not physical leakage."
            )
        elif pattern == "heat_demand_surge":
            evidence.append(
                f"Both metered consumption ({feats['consumption_pct_change']*100:+.1f}%) and inflow ({feats['inflow_pct_change']*100:+.1f}%) increased together while night flow stayed flat ({nf_pct_str}) — consistent with a demand surge."
            )
        elif pattern == "combined_leak_and_demand":
            evidence.append(
                f"Both elevated night flow ({nf_pct_str}) AND higher metered consumption ({feats['consumption_pct_change']*100:+.1f}%) indicate combined physical loss and demand increase."
            )

        estimated_nrw_low = round(max(0.0, feats["apparent_loss_delta_kl"] * 0.85), 1)
        estimated_nrw_high = round(max(estimated_nrw_low, feats["apparent_loss_delta_kl"] * 1.15), 1)

        return {
            "role": "temporal_water_loss",
            "status": "degraded_fallback" if fallback_used else "ok",
            "fallback_used": fallback_used,
            "model_version": version,
            "leak_probability": round(leak_prob, 4),
            "anomaly_score": round(iso_score, 4),
            "ensemble_std": ensemble_std,
            "member_probs": member_probs,
            "reliability": reliability,
            "pattern": pattern,
            "history_window_days": base["window_days"],
            "persistence_days": int(feats["night_flow_persistence_days"]),
            "cusum": round(feats["night_flow_cusum"], 2),
            "night_flow_pct_change": round(feats["night_flow_pct_change"] * 100, 1),
            "apparent_loss_delta_kl": round(feats["apparent_loss_delta_kl"], 1),
            "estimated_excess_nrw_band_kl_day": [estimated_nrw_low, estimated_nrw_high],
            "latest_observation_ts": causal_stats["latest_ts"],
            "flags_updated_at": causal_stats.get("flags_updated_at"),
            "data_quality_flags": flags,
            "evidence": evidence,
        }
