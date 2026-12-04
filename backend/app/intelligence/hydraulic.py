from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import joblib
import numpy as np

from app.core.config import get_settings
from app.intelligence.features import HYDRAULIC_FEATURES, ensure_utc


SEVERITY_NUM = {"low": 1.0, "medium": 2.0, "high": 3.0}


class HydraulicStressIntelligence:
    """Module 2: Hydraulic & Operational Stress Intelligence (Multi-Cause LightGBM + Pressure/WO Stress)."""

    def __init__(self, artifacts_dir: Optional[Path] = None):
        self.artifacts_dir = artifacts_dir or get_settings().artifacts_dir
        self.artifact = None
        self.model_version = "hydraulic-policy-fallback-v1.0"
        self.load_error: Optional[str] = None
        self._load()

    def _load(self):
        path = self.artifacts_dir / "hydraulic_model.joblib"
        if path.exists():
            try:
                self.artifact = joblib.load(path)
                self.model_version = self.artifact.get("model_version", "hydraulic-multicause-lgbm-v1.0")
                self.load_error = None
            except Exception as exc:
                self.artifact = None
                self.load_error = str(exc)
        else:
            self.load_error = "Model artifact hydraulic_model.joblib not found"

    @property
    def is_model_available(self) -> bool:
        return self.artifact is not None

    def evaluate(
        self,
        causal_stats: dict[str, Any],
        pressure_events: list[dict[str, Any]],
        sensor_feed: Optional[dict[str, Any]],
        open_work_orders: list[dict[str, Any]],
        replay_clock: datetime,
        force_unavailable: bool = False,
    ) -> dict[str, Any]:
        if force_unavailable:
            return {
                "role": "hydraulic_operational_stress",
                "status": "unavailable",
                "fallback_used": True,
                "model_version": "role-unavailable",
                "stress_score": None,
                "reliability": 0.0,
                "feed_status": "unknown",
                "contributing_causes": [],
                "cause_probabilities": {},
                "evidence": ["Hydraulic & operational stress module is currently unavailable."],
            }

        clock = ensure_utc(replay_clock)
        feed_status = (sensor_feed or {}).get("feed_status", "live")
        last_live_at = ensure_utc(sensor_feed["last_live_at"]) if sensor_feed and sensor_feed.get("last_live_at") else clock
        staleness_minutes = max(0.0, (clock - last_live_at).total_seconds() / 60.0)
        feed_degraded = feed_status in ("stale", "offline") or staleness_minutes > 30.0

        # Active pressure events
        max_sev = 0.0
        min_pressure = None
        active_pe_count = 0
        for pe in pressure_events:
            sev_val = SEVERITY_NUM.get(str(pe.get("severity", "low")).lower(), 1.0)
            if sev_val > max_sev:
                max_sev = sev_val
            pkpa = float(pe.get("pressure_kpa", 160.0))
            if min_pressure is None or pkpa < min_pressure:
                min_pressure = pkpa
            if pe.get("ts_end") is None:
                active_pe_count += 1

        pressure_dev = ((min_pressure - 160.0) / 160.0) if min_pressure is not None else 0.0

        # Open work order age & SLA urgency
        max_wo_age = 0.0
        max_sla_urgency = 0.0
        open_wo_summaries = []
        for wo in open_work_orders:
            if wo.get("status") == "closed":
                continue
            opened = ensure_utc(wo["opened_at"])
            age_days = max(0.0, (clock - opened).total_seconds() / 86400.0)
            sla_rem = wo.get("sla_hours_remaining")
            sla_urg = float(np.clip(1.0 - (float(sla_rem) / 144.0), 0.1, 1.0)) if sla_rem is not None else 0.4
            max_wo_age = max(max_wo_age, age_days)
            max_sla_urgency = max(max_sla_urgency, sla_urg)
            open_wo_summaries.append({
                "wo_id": wo["wo_id"],
                "type": wo["type"],
                "status": wo["status"],
                "age_days": round(age_days, 1),
                "sla_hours_remaining": sla_rem,
                "assignee_role": wo.get("assignee_role"),
            })

        feats = dict(causal_stats.get("features") or {})
        feat_cols = self.artifact.get("features", HYDRAULIC_FEATURES) if self.artifact else HYDRAULIC_FEATURES
        for k in set(HYDRAULIC_FEATURES) | set(feat_cols):
            feats.setdefault(k, 0.0)
        feats["pressure_drop_severity_num"] = float(max_sev)
        feats["pressure_kpa_dev"] = float(pressure_dev)
        feats["feed_degraded_flag"] = 1.0 if feed_degraded else 0.0
        feats["open_wo_age_days"] = float(max_wo_age)
        feats["open_wo_sla_urgency"] = float(max_sla_urgency)

        fallback_used = False
        ensemble_std = 0.0
        if self.artifact is not None and causal_stats.get("has_data"):
            clf = self.artifact["classifier"]
            classes = self.artifact["classes"]
            x = np.array([[float(feats.get(c, 0.0)) for c in feat_cols]], dtype=float)
            members = self.artifact.get("members")
            weights = self.artifact.get("member_weights")
            if members:
                m_arrs = np.array([m.predict_proba(x)[0] for m in members.values()], dtype=float)
                w_arr = np.array(weights if weights else [1.0] * len(m_arrs), dtype=float)
                w_arr = w_arr / np.sum(w_arr)
                probs_arr = np.tensordot(w_arr, m_arrs, axes=([0], [0]))
                ensemble_std = round(float(np.mean(np.std(m_arrs, axis=0))), 4)
            else:
                probs_arr = clf.predict_proba(x)[0]
            cause_probs = {str(cls): round(float(p), 4) for cls, p in zip(classes, probs_arr)}
            version = self.model_version
        else:
            fallback_used = True
            version = "hydraulic-policy-fallback-v1.0"
            is_bill = feats["has_billing_batch_flag"] > 0.5 or feats["is_negative_apparent_loss"] > 0.5
            leak_s = float(np.clip(feats["night_flow_zscore_mad"] / 5.0, 0.0, 1.0)) * (0.1 if is_bill else 1.0)
            heat_s = float(np.clip(feats["consumption_pct_change"] / 0.15, 0.0, 1.0)) * (0.1 if is_bill else 1.0)
            cause_probs = {
                "billing_artifact": 0.85 if is_bill else 0.02,
                "combined_stress": round(min(leak_s, heat_s), 4),
                "physical_leak": round(max(0.0, leak_s - 0.5 * min(leak_s, heat_s)), 4),
                "heat_demand_surge": round(max(0.0, heat_s - 0.5 * min(leak_s, heat_s)), 4),
                "normal": round(max(0.05, 1.0 - max(leak_s, heat_s, 0.85 if is_bill else 0.0)), 4),
            }

        # Explicit physical-balance guardrail: billing_batch or negative apparent loss with flat night flow
        if feats["has_billing_batch_flag"] > 0.5 or (
            feats["is_negative_apparent_loss"] > 0.5 and feats["night_flow_pct_change"] < 0.06
        ):
            cause_probs["billing_artifact"] = max(cause_probs.get("billing_artifact", 0.0), 0.88)
            cause_probs["physical_leak"] = min(cause_probs.get("physical_leak", 0.0), 0.08)
            cause_probs["combined_stress"] = min(cause_probs.get("combined_stress", 0.0), 0.04)

        # Explicit multi-cause check: when BOTH physical leak (night flow > +12%) AND consumption uplift (>= +12%) occur
        if feats["night_flow_pct_change"] >= 0.12 and feats["consumption_pct_change"] >= 0.12 and feats["apparent_loss_delta_kl"] > 20:
            cause_probs["combined_stress"] = max(cause_probs.get("combined_stress", 0.0), 0.65)

        contributing_causes = [
            c for c, p in sorted(cause_probs.items(), key=lambda kv: kv[1], reverse=True)
            if c != "normal" and p >= 0.22
        ]
        if not contributing_causes:
            contributing_causes = ["normal"]

        # Hydraulic & operational stress score (0..1)
        pressure_component = float(np.clip(max_sev / 3.0, 0.0, 1.0)) * (0.65 if feed_degraded else 1.0)
        wo_component = float(np.clip(0.5 * min(max_wo_age / 14.0, 1.0) + 0.5 * max_sla_urgency, 0.0, 1.0))
        ml_leak_component = float(
            np.clip(cause_probs.get("physical_leak", 0.0) + cause_probs.get("combined_stress", 0.0), 0.0, 1.0)
        )
        stress_score = round(
            float(np.clip(0.45 * ml_leak_component + 0.30 * pressure_component + 0.25 * wo_component, 0.0, 1.0)),
            4,
        )

        # Reliability MUST drop when pressure feed is stale or offline — NEVER treat missing pressure as normal!
        if feed_status == "offline":
            reliability = 0.25
        elif feed_status == "stale" or staleness_minutes > 30:
            reliability = 0.42
        else:
            reliability = 0.88 if not fallback_used else 0.70

        evidence = []
        if feed_status == "offline":
            evidence.append(
                f"Pressure sensor {sensor_feed['sensor_id']} is OFFLINE (last live at {last_live_at.strftime('%Y-%m-%d %H:%M UTC')}, {int(staleness_minutes)} min ago). Missing pressure is NOT treated as normal."
            )
        elif feed_status == "stale":
            evidence.append(
                f"Pressure sensor {sensor_feed['sensor_id']} feed is DELAYED/STALE (last live at {last_live_at.strftime('%Y-%m-%d %H:%M UTC')}, {int(staleness_minutes)} min ago). Hydraulic reliability reduced."
            )
        elif min_pressure is not None:
            evidence.append(
                f"Pressure feed live ({sensor_feed['sensor_id'] if sensor_feed else 'sensor'}); lowest recorded event {min_pressure:.0f} kPa (severity={max_sev:.0f}/3, active={active_pe_count})."
            )
        else:
            evidence.append("Pressure feed live with no active pressure drop events recorded.")

        if open_wo_summaries:
            top_wo = sorted(open_wo_summaries, key=lambda w: w["age_days"], reverse=True)[0]
            evidence.append(
                f"{len(open_wo_summaries)} open work order(s): {top_wo['wo_id']} ({top_wo['type'].replace('_', ' ')}) open {top_wo['age_days']:.0f}d, SLA remaining {top_wo['sla_hours_remaining']}h."
            )
        else:
            evidence.append("No open work orders currently active in this DMA.")

        return {
            "role": "hydraulic_operational_stress",
            "status": "degraded_feed" if feed_degraded else ("degraded_fallback" if fallback_used else "ok"),
            "fallback_used": fallback_used,
            "model_version": version,
            "stress_score": stress_score,
            "ensemble_std": ensemble_std,
            "reliability": round(reliability, 3),
            "feed_status": feed_status,
            "sensor_id": (sensor_feed or {}).get("sensor_id"),
            "last_live_at": last_live_at.isoformat(),
            "staleness_minutes": round(staleness_minutes, 1),
            "min_pressure_kpa": min_pressure,
            "open_work_orders": open_wo_summaries,
            "contributing_causes": contributing_causes,
            "cause_probabilities": cause_probs,
            "evidence": evidence,
        }
