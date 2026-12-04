from datetime import datetime, timezone
from typing import Any, Optional
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Case,
    Crew,
    CriticalSite,
    DMA,
    DMAMetric,
    IntelligenceSnapshot,
    PressureEvent,
    SensorFeed,
    WorkOrder,
)
from app.fusion.explainer import build_grounded_explanations
from app.ingestion.loader import get_system_state
from app.ingestion.validator import parse_iso_utc
from app.intelligence.features import compute_dma_causal_features, ensure_utc
from app.intelligence.hydraulic import HydraulicStressIntelligence
from app.intelligence.impact_ranker import ImpactAndCrewIntelligence
from app.intelligence.nlp import CitizenReportNLPIntelligence
from app.intelligence.temporal import TemporalIntelligence

POLICY_VERSION = "fusion-policy-v1.2"


class AdaptiveFusionEngine:
    """
    Central Fusion & Ranking Engine coordinating all 4 intelligence modules:
      1. Temporal Water Loss Intelligence
      2. Hydraulic & Operational Stress Intelligence
      3. Multilingual Citizen Report NLP Intelligence
      4. Impact & Crew Prioritization Intelligence

    Keeps operational_priority, issue_likelihood, and confidence conceptually distinct.
    Handles signal conflict (Scenario B), per-DMA degraded feeds (Scenario C),
    billing artifacts (Scenario A), combined stress (Scenario D), and role outages.
    """

    def __init__(self):
        self.temporal = TemporalIntelligence()
        self.hydraulic = HydraulicStressIntelligence()
        self.nlp = CitizenReportNLPIntelligence()
        self.impact = ImpactAndCrewIntelligence()
        self._last_good_queue: Optional[dict[str, Any]] = None

    def model_health(self, disabled_roles: list[str]) -> dict[str, Any]:
        return {
            "policy_version": POLICY_VERSION,
            "roles": {
                "temporal_water_loss": {
                    "model_version": self.temporal.model_version,
                    "artifact_loaded": self.temporal.is_model_available,
                    "disabled_by_fault_test": "temporal" in disabled_roles,
                    "status": "unavailable" if "temporal" in disabled_roles else ("ok" if self.temporal.is_model_available else "fallback"),
                },
                "hydraulic_operational_stress": {
                    "model_version": self.hydraulic.model_version,
                    "artifact_loaded": self.hydraulic.is_model_available,
                    "disabled_by_fault_test": "hydraulic" in disabled_roles,
                    "status": "unavailable" if "hydraulic" in disabled_roles else ("ok" if self.hydraulic.is_model_available else "fallback"),
                },
                "citizen_report_nlp": {
                    "model_version": self.nlp.model_version,
                    "artifact_loaded": self.nlp.is_model_available,
                    "disabled_by_fault_test": "nlp" in disabled_roles,
                    "status": "unavailable" if "nlp" in disabled_roles else ("ok" if self.nlp.is_model_available else "fallback"),
                },
                "impact_and_crew_prioritization": {
                    "model_version": self.impact.fallback_version if "impact" in disabled_roles else self.impact.model_version,
                    "artifact_loaded": True,
                    "disabled_by_fault_test": "impact" in disabled_roles,
                    "status": "fallback" if "impact" in disabled_roles else "ok",
                },
            },
        }

    def evaluate_all_dmas(self, db: Session, persist_snapshots: bool = True) -> dict[str, Any]:
        settings = get_settings()
        clock_str = get_system_state(db, "replay_clock", settings.default_replay_clock)
        replay_clock = parse_iso_utc(clock_str)
        global_ingest_status = get_system_state(db, "global_ingest_status", "ok")
        disabled_roles = list(get_system_state(db, "disabled_roles", []) or [])
        active_scenarios = list(get_system_state(db, "active_scenarios", []) or [])

        # Run Module 3 (NLP) corpus-wide deduplication & clustering first (unless disabled)
        if "nlp" not in disabled_roles:
            nlp_corpus = self.nlp.process_all_reports(db, replay_clock, persist=persist_snapshots)
        else:
            nlp_corpus = {"per_dma": {}, "ambiguous_count": 0, "total_reports": 0, "total_duplicates": 0}

        dmas = db.query(DMA).order_by(DMA.dma_id.asc()).all()
        crews_rows = db.query(Crew).all()
        crews_list = [
            {
                "crew_id": c.crew_id,
                "crew_name": c.crew_name,
                "crew_type": c.crew_type,
                "assignee_role": c.assignee_role,
                "shift": c.shift,
                "status": c.status,
                "base_zone_code": c.base_zone_code,
                "max_jobs_per_shift": c.max_jobs_per_shift,
            }
            for c in crews_rows
        ]
        # Count active assigned/in_progress cases per crew
        active_cases = (
            db.query(Case)
            .filter(Case.status.in_(["assigned", "acknowledged", "in_progress"]))
            .all()
        )
        active_assignments: dict[str, int] = {}
        for ac in active_cases:
            if ac.assigned_crew_id:
                active_assignments[ac.assigned_crew_id] = active_assignments.get(ac.assigned_crew_id, 0) + 1

        evaluated_items = []

        for dma in dmas:
            dma_dict = {
                "dma_id": dma.dma_id,
                "name": dma.name,
                "zone_code": dma.zone_code,
                "centroid_lat": dma.centroid_lat,
                "centroid_lon": dma.centroid_lon,
                "population_est": dma.population_est,
                "pipe_km_est": dma.pipe_km_est,
                "boundary_source": dma.boundary_source,
            }

            # Strictly exclude ground_truth_tag when fetching operational metrics!
            metric_objs = (
                db.query(
                    DMAMetric.ts,
                    DMAMetric.metered_consumption_kl,
                    DMAMetric.night_flow_kl_h,
                    DMAMetric.inflow_kl,
                    DMAMetric.data_quality_flags,
                    DMAMetric.flags_updated_at,
                    DMAMetric.source_provenance,
                )
                .filter(DMAMetric.dma_id == dma.dma_id)
                .order_by(DMAMetric.ts.asc())
                .all()
            )
            # Filter metrics to observations <= replay_clock (allow same-day daily T00:00:00Z rows)
            metric_dicts = [
                {
                    "ts": m.ts,
                    "metered_consumption_kl": m.metered_consumption_kl,
                    "night_flow_kl_h": m.night_flow_kl_h,
                    "inflow_kl": m.inflow_kl,
                    "data_quality_flags": m.data_quality_flags,
                    "flags_updated_at": m.flags_updated_at,
                    "source_provenance": m.source_provenance,
                }
                for m in metric_objs
                if ensure_utc(m.ts) <= replay_clock
            ]
            causal_stats = compute_dma_causal_features(metric_dicts)

            pe_objs = db.query(PressureEvent).filter(PressureEvent.dma_id == dma.dma_id).all()
            pe_dicts = [
                {
                    "event_id": p.event_id,
                    "ts_start": p.ts_start,
                    "ts_end": p.ts_end,
                    "severity": p.severity,
                    "pressure_kpa": p.pressure_kpa,
                    "sensor_id": p.sensor_id,
                    "feed_status": p.feed_status,
                }
                for p in pe_objs
                if ensure_utc(p.ts_start) <= replay_clock
            ]

            sf_obj = db.query(SensorFeed).filter(SensorFeed.dma_id == dma.dma_id).first()
            sf_dict = (
                {
                    "sensor_id": sf_obj.sensor_id,
                    "feed_status": sf_obj.feed_status,
                    "last_live_at": sf_obj.last_live_at,
                    "status_updated_at": sf_obj.status_updated_at,
                }
                if sf_obj
                else None
            )

            wo_objs = db.query(WorkOrder).filter(WorkOrder.dma_id == dma.dma_id).all()
            wo_dicts = [
                {
                    "wo_id": w.wo_id,
                    "opened_at": w.opened_at,
                    "type": w.type,
                    "status": w.status,
                    "priority_hint": w.priority_hint,
                    "sla_hours_remaining": w.sla_hours_remaining,
                    "assignee_role": w.assignee_role,
                }
                for w in wo_objs
                if ensure_utc(w.opened_at) <= replay_clock
            ]

            cs_objs = db.query(CriticalSite).filter(CriticalSite.dma_id == dma.dma_id).all()
            cs_dicts = [
                {
                    "site_id": s.site_id,
                    "name": s.name,
                    "site_type": s.site_type,
                    "lat": s.lat,
                    "lon": s.lon,
                }
                for s in cs_objs
            ]

            # Execute all 4 intelligence modules
            t_out = self.temporal.evaluate(causal_stats, force_unavailable="temporal" in disabled_roles)
            h_out = self.hydraulic.evaluate(
                causal_stats, pe_dicts, sf_dict, wo_dicts, replay_clock, force_unavailable="hydraulic" in disabled_roles
            )
            n_out = self.nlp.evaluate_dma(dma.dma_id, nlp_corpus, force_unavailable="nlp" in disabled_roles)
            i_out = self.impact.evaluate_dma_impact(
                dma_dict, cs_dicts, wo_dicts, t_out, force_fallback="impact" in disabled_roles
            )

            fused = self._fuse_single_dma(dma_dict, causal_stats, t_out, h_out, n_out, i_out, disabled_roles, replay_clock)
            evaluated_items.append(fused)

        # Rank dynamically by operational_priority desc, then issue_likelihood desc, then dma_id asc
        evaluated_items.sort(
            key=lambda x: (-x["operational_priority"], -x["issue_likelihood"], x["dma_id"])
        )
        for rank_idx, item in enumerate(evaluated_items, start=1):
            item["rank"] = rank_idx

        # Run Module 4 constrained crew optimizer across ranked queue
        crew_recs = self.impact.optimize_crew_recommendations(
            evaluated_items, crews_list, active_assignments, force_fallback="impact" in disabled_roles
        )
        for item in evaluated_items:
            item["crew_recommendation"] = crew_recs[item["dma_id"]]

        # Persist snapshots for audit/history if requested
        eval_ts = datetime.now(timezone.utc)
        if persist_snapshots:
            for item in evaluated_items:
                db.add(
                    IntelligenceSnapshot(
                        dma_id=item["dma_id"],
                        evaluated_at=eval_ts,
                        replay_clock=replay_clock,
                        model_versions=item["model_versions"],
                        policy_version=POLICY_VERSION,
                        temporal_output=item["roles"]["temporal"],
                        hydraulic_output=item["roles"]["hydraulic"],
                        nlp_output=item["roles"]["nlp"],
                        impact_output=item["roles"]["impact"],
                        fusion_output={
                            "suspected_issue": item["suspected_issue"],
                            "contributing_causes": item["contributing_causes"],
                            "conflict_detected": item["conflict_detected"],
                            "conflict_type": item["conflict_type"],
                            "recommended_next_step": item["explanation"]["recommended_next_step"],
                        },
                        rank_position=item["rank"],
                        operational_priority=item["operational_priority"],
                        issue_likelihood=item["issue_likelihood"],
                        confidence=item["confidence"],
                        degraded_mode=item["degraded_mode"],
                        review_required=item["review_required"],
                    )
                )
            db.commit()

        result = {
            "evaluated_at": eval_ts.isoformat(),
            "replay_clock": replay_clock.isoformat(),
            "policy_version": POLICY_VERSION,
            "global_ingest_status": global_ingest_status,
            "active_scenarios": active_scenarios,
            "disabled_roles": disabled_roles,
            "any_degraded": any(i["degraded_mode"] for i in evaluated_items) or bool(disabled_roles) or global_ingest_status != "ok",
            "crews_summary": {
                "total": len(crews_list),
                "available": sum(1 for c in crews_list if c["status"] == "available"),
                "busy": sum(1 for c in crews_list if c["status"] == "busy"),
                "off_shift": sum(1 for c in crews_list if c["status"] == "off_shift"),
            },
            "queue": evaluated_items,
        }
        self._last_good_queue = result
        return result

    def _fuse_single_dma(
        self,
        dma: dict[str, Any],
        causal_stats: dict[str, Any],
        t_out: dict[str, Any],
        h_out: dict[str, Any],
        n_out: dict[str, Any],
        i_out: dict[str, Any],
        disabled_roles: list[str],
        replay_clock: datetime,
    ) -> dict[str, Any]:
        missing_roles = []
        if t_out.get("status") == "unavailable":
            missing_roles.append("temporal_water_loss")
        if h_out.get("status") == "unavailable":
            missing_roles.append("hydraulic_operational_stress")
        if n_out.get("status") == "unavailable":
            missing_roles.append("citizen_report_nlp")
        if i_out.get("fallback_used"):
            missing_roles.append("impact_optimizer_fallback")

        t_prob = float(t_out["leak_probability"]) if t_out.get("leak_probability") is not None else None
        h_score = float(h_out["stress_score"]) if h_out.get("stress_score") is not None else None
        n_score = float(n_out["report_signal_score"]) if n_out.get("report_signal_score") is not None else None
        i_score = float(i_out["impact_score"])

        # Dynamic weight renormalization across available intelligence signals
        # Avoid treating Temporal and Hydraulic as fully independent (shared water-balance features)
        weights = {}
        if t_prob is not None:
            weights["temporal"] = 0.44
        if h_score is not None:
            weights["hydraulic"] = 0.32 if h_out.get("feed_status") == "live" else 0.20
        if n_score is not None:
            weights["nlp"] = 0.24
        w_sum = sum(weights.values()) or 1.0

        # Base issue likelihood (0..1)
        raw_likelihood = (
            (weights.get("temporal", 0) * (t_prob or 0.0))
            + (weights.get("hydraulic", 0) * (h_score or 0.0))
            + (weights.get("nlp", 0) * (n_score or 0.0))
        ) / w_sum

        # Detect signal regimes and conflicts
        t_pattern = t_out.get("pattern", "normal_operation")
        h_causes = h_out.get("contributing_causes") or ["normal"]
        feed_status = h_out.get("feed_status", "live")
        metric_flags = causal_stats.get("flags", ["ok"])

        is_stale_or_offline = (
            feed_status in ("stale", "offline")
            or "stale" in metric_flags
            or h_out.get("staleness_minutes", 0) > 30
        )

        # Conflict Detection: Citizen report surge while SCADA night flow & hydraulic water balance stay flat
        report_surge = (n_out.get("raw_report_count", 0) >= 4) or (n_out.get("independent_evidence_count", 0) >= 3)
        nf_flat = abs(float(t_out.get("night_flow_pct_change") or 0.0)) < 6.0
        al_flat = float(t_out.get("apparent_loss_delta_kl") or 0.0) < 15.0
        scada_flat = (t_prob is not None and t_prob < 0.30) and nf_flat and al_flat
        conflict_detected = False
        conflict_type = None

        if report_surge and scada_flat:
            conflict_detected = True
            conflict_type = "report_vs_scada_conflict"

        # Determine primary suspected_issue and contributing_causes
        contributing_causes = []
        if t_pattern == "billing_batch_artifact" or (
            h_out.get("cause_probabilities", {}).get("billing_artifact", 0.0) >= 0.70 and (t_prob or 0) < 0.25
        ):
            suspected_issue = "billing_batch_artifact"
            contributing_causes = ["billing_batch_artifact"]
            issue_likelihood = min(raw_likelihood, 0.14)
        elif conflict_type == "report_vs_scada_conflict":
            suspected_issue = "report_driven_verification"
            contributing_causes = ["citizen_report_surge", "flat_scada_conflict"]
            # Do NOT inflate leak likelihood just from repeated citizen complaints
            issue_likelihood = float(np.clip(min(raw_likelihood, 0.36), 0.15, 0.38))
        elif t_pattern == "combined_leak_and_demand" or "combined_stress" in h_causes:
            suspected_issue = "combined_leak_and_demand"
            contributing_causes = ["physical_leak", "heat_demand_surge"]
            issue_likelihood = float(np.clip(max(raw_likelihood, (t_prob or 0.5) * 0.85), 0.0, 0.96))
        elif t_pattern in ("persistent_physical_leak", "physical_leak_onset") or (
            h_out.get("cause_probabilities", {}).get("physical_leak", 0.0) >= 0.45 and (t_prob is None or t_prob >= 0.30)
        ):
            suspected_issue = t_pattern if t_pattern in ("persistent_physical_leak", "physical_leak_onset") else "physical_leak_onset"
            contributing_causes = ["physical_leak"]
            if n_out.get("independent_evidence_count", 0) >= 2:
                contributing_causes.append("citizen_complaints")
            if h_out.get("open_work_orders"):
                contributing_causes.append("aged_work_order")
            issue_likelihood = float(np.clip(max(raw_likelihood, (t_prob or 0.5) * 0.82), 0.0, 0.96))
        elif t_pattern == "heat_demand_surge" or "heat_demand_surge" in h_causes:
            suspected_issue = "heat_demand_surge"
            contributing_causes = ["heat_demand_surge"]
            issue_likelihood = float(np.clip(raw_likelihood * 0.55, 0.05, 0.35))
        elif not weights:
            suspected_issue = "degraded_insufficient_data"
            contributing_causes = ["missing_intelligence_roles"]
            issue_likelihood = 0.25
        else:
            suspected_issue = "normal_operation"
            contributing_causes = ["normal_operation"]
            issue_likelihood = float(np.clip(raw_likelihood, 0.0, 0.35))

        # Independent-modality agreement boost (SCADA physical leak + independent citizen reports)
        if (
            suspected_issue in ("persistent_physical_leak", "physical_leak_onset", "combined_leak_and_demand")
            and (n_out.get("independent_evidence_count", 0) >= 2)
        ):
            issue_likelihood = min(0.96, issue_likelihood + 0.06)

        # Operational Priority (0..100) — SEPARATE from confidence!
        # Combines issue_likelihood + operational impact (critical sites, population, SLA) + verification urgency
        if suspected_issue == "billing_batch_artifact":
            operational_priority = round(float(np.clip(18.0 + 18.0 * i_score, 12.0, 36.0)), 1)
        elif suspected_issue == "report_driven_verification":
            # Stays visible for verification because citizens + clinics may be affected, but below confirmed physical leaks
            operational_priority = round(
                float(np.clip(38.0 + 22.0 * i_score + 12.0 * (n_score or 0.0), 35.0, 66.0)), 1
            )
        elif suspected_issue == "heat_demand_surge":
            operational_priority = round(float(np.clip(22.0 + 20.0 * i_score, 15.0, 44.0)), 1)
        else:
            # Physical leaks & normal operation
            open_wo_boost = 8.0 if h_out.get("open_work_orders") else 0.0
            operational_priority = round(
                float(np.clip(64.0 * issue_likelihood + 28.0 * i_score + open_wo_boost, 5.0, 98.0)), 1
            )

        # Confidence / Evidence Reliability Score (0..1) — NEVER falsely high under degraded or conflicting conditions!
        rel_values = []
        if t_out.get("status") != "unavailable":
            rel_values.append(float(t_out.get("reliability", 0.5)))
        if h_out.get("status") != "unavailable":
            rel_values.append(float(h_out.get("reliability", 0.5)))
        if n_out.get("status") != "unavailable" and n_out.get("raw_report_count", 0) > 0:
            rel_values.append(float(n_out.get("reliability", 0.5)))

        confidence = float(np.mean(rel_values)) if rel_values else 0.25

        # Agreement bonus only when live SCADA and independent citizen reports agree
        if (
            not is_stale_or_offline
            and not conflict_detected
            and suspected_issue in ("persistent_physical_leak", "physical_leak_onset", "combined_leak_and_demand")
            and n_out.get("independent_evidence_count", 0) >= 2
        ):
            confidence = min(0.92, confidence + 0.05)

        # Penalize for conflicts, staleness, offline feeds, or missing roles
        if conflict_detected:
            confidence = min(confidence - 0.28, 0.46)
        if feed_status == "offline":
            confidence = min(confidence, 0.38)
        elif is_stale_or_offline:
            confidence = min(confidence, 0.52)
        if missing_roles:
            confidence -= 0.18 * len(missing_roles)

        confidence = round(float(np.clip(confidence, 0.15, 0.93)), 3)

        degraded_mode = bool(is_stale_or_offline or missing_roles or t_out.get("fallback_used") or h_out.get("fallback_used"))
        review_required = bool(
            degraded_mode
            or conflict_detected
            or confidence < 0.65
            or suspected_issue in ("report_driven_verification", "billing_batch_artifact", "degraded_insufficient_data")
        )

        # Risk level label (communicated with text + badge, never color alone)
        if operational_priority >= 70.0:
            risk_level = "high"
        elif operational_priority >= 42.0:
            risk_level = "medium"
        else:
            risk_level = "low"

        fusion_meta = {
            "suspected_issue": suspected_issue,
            "contributing_causes": contributing_causes,
            "confidence": confidence,
            "degraded_mode": degraded_mode,
            "conflict_detected": conflict_detected,
            "conflict_type": conflict_type,
            "missing_roles": missing_roles,
        }
        explanation = build_grounded_explanations(dma, t_out, h_out, n_out, i_out, fusion_meta)

        # Role contribution breakdown for UI explainability
        def _contrib_label(val: Optional[float]) -> str:
            if val is None:
                return "Unavailable"
            if val >= 0.60:
                return "High"
            if val >= 0.30:
                return "Medium"
            return "Low"

        role_contributions = {
            "temporal": {"score": round(t_prob, 3) if t_prob is not None else None, "level": _contrib_label(t_prob), "status": t_out["status"]},
            "hydraulic": {"score": round(h_score, 3) if h_score is not None else None, "level": _contrib_label(h_score), "status": h_out["status"]},
            "nlp": {"score": round(n_score, 3) if n_score is not None else None, "level": _contrib_label(n_score), "status": n_out["status"]},
            "impact": {"score": round(i_score, 3), "level": _contrib_label(i_score), "status": i_out["status"]},
        }

        return {
            "dma_id": dma["dma_id"],
            "dma_name": dma["name"],
            "zone_code": dma["zone_code"],
            "centroid_lat": dma["centroid_lat"],
            "centroid_lon": dma["centroid_lon"],
            "population_est": dma["population_est"],
            "pipe_km_est": dma["pipe_km_est"],
            "suspected_issue": suspected_issue,
            "issue_label": explanation["issue_label"],
            "contributing_causes": contributing_causes,
            "risk_level": risk_level,
            "operational_priority": operational_priority,
            "issue_likelihood": round(issue_likelihood, 3),
            "confidence": confidence,
            "confidence_type": "heuristic_evidence_reliability",
            "degraded_mode": degraded_mode,
            "review_required": review_required,
            "conflict_detected": conflict_detected,
            "conflict_type": conflict_type,
            "missing_roles": missing_roles,
            "data_freshness": {
                "sensor_id": h_out.get("sensor_id"),
                "feed_status": feed_status,
                "last_live_at": h_out.get("last_live_at"),
                "staleness_minutes": h_out.get("staleness_minutes", 0.0),
                "latest_metric_ts": causal_stats.get("latest_ts"),
                "flags_updated_at": causal_stats.get("flags_updated_at"),
                "data_quality_flags": metric_flags,
            },
            "latest_metrics": causal_stats.get("latest_values", {}),
            "baseline_metrics": causal_stats.get("baseline_values", {}),
            "role_contributions": role_contributions,
            "roles": {
                "temporal": t_out,
                "hydraulic": h_out,
                "nlp": n_out,
                "impact": i_out,
            },
            "explanation": explanation,
            "model_versions": {
                "temporal": t_out["model_version"],
                "hydraulic": h_out["model_version"],
                "nlp": n_out["model_version"],
                "impact": i_out["model_version"],
                "fusion_policy": POLICY_VERSION,
            },
            "evaluated_at": replay_clock.isoformat(),
        }
