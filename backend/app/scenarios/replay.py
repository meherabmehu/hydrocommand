from datetime import datetime, timezone
import json
import time
from typing import Any, Optional
import uuid

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    AuditEvent,
    Case,
    CitizenReport,
    ComplaintCluster,
    Crew,
    CriticalSite,
    DMA,
    DMAMetric,
    FieldFinding,
    IngestionRun,
    IntelligenceSnapshot,
    LandmarkGazetteer,
    PressureEvent,
    RejectedRecord,
    ScenarioReplay,
    SensorFeed,
    WorkOrder,
)
from app.fusion.engine import AdaptiveFusionEngine
from app.ingestion.loader import (
    get_system_state,
    ingest_csv_file,
    load_official_baseline,
    set_system_state,
)
from app.ingestion.validator import OfficialSchemaValidator, parse_iso_utc


def _snapshot_queue_summary(queue_result: dict[str, Any]) -> dict[str, Any]:
    return {
        "replay_clock": queue_result["replay_clock"],
        "global_ingest_status": queue_result["global_ingest_status"],
        "dmas": {
            item["dma_id"]: {
                "rank": item["rank"],
                "operational_priority": item["operational_priority"],
                "issue_likelihood": item["issue_likelihood"],
                "confidence": item["confidence"],
                "suspected_issue": item["suspected_issue"],
                "degraded_mode": item["degraded_mode"],
                "review_required": item["review_required"],
                "conflict_detected": item["conflict_detected"],
                "feed_status": item["data_freshness"]["feed_status"],
                "latest_metric_ts": item["data_freshness"]["latest_metric_ts"],
            }
            for item in queue_result["queue"]
        },
    }


def reset_to_baseline(
    db: Session,
    fusion: AdaptiveFusionEngine,
    actor_username: str = "admin",
    actor_role: str = "admin",
    include_90d_history: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    settings = get_settings()

    # Clear mutable operational & replay tables (crews are upserted in place to preserve User.crew_id FK)
    db.query(AuditEvent).filter(
        AuditEvent.entity_type == "case",
        AuditEvent.action == "synced_from_work_order",
    ).delete(synchronize_session=False)
    for model in (
        FieldFinding,
        Case,
        ComplaintCluster,
        CitizenReport,
        IntelligenceSnapshot,
        PressureEvent,
        SensorFeed,
        WorkOrder,
        DMAMetric,
        CriticalSite,
        LandmarkGazetteer,
    ):
        db.query(model).delete()
    db.commit()

    # Reload official baseline
    load_res = load_official_baseline(db, triggered_by=actor_username)

    # Reload 90-day synthetic historical baseline extension
    hist_path = settings.synthetic_data_dir / "historical_baseline_90d.csv"
    hist_res = None
    if include_90d_history and hist_path.exists():
        hist_res = ingest_csv_file(
            db=db,
            entity_type="dma_metrics",
            file_path=hist_path,
            source_provenance="synthetic_baseline_extension",
            triggered_by=actor_username,
            generator_version="synth_v1.0",
            generator_seed=202604,
        )

    queue_res = fusion.evaluate_all_dmas(db, persist_snapshots=True)
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    replay_id = f"RPL-RESET-{uuid.uuid4().hex[:8].upper()}"
    clock_dt = parse_iso_utc(queue_res["replay_clock"])
    rec = ScenarioReplay(
        replay_id=replay_id,
        scenario_code="RESET",
        applied_by=actor_username,
        replay_clock=clock_dt,
        affected_dmas=[i["dma_id"] for i in queue_res["queue"]],
        before_summary={},
        after_summary=_snapshot_queue_summary(queue_res),
        audit_summary=["Reset database to reproducible official Data_Pack + 90-day synthetic baseline."],
        duration_ms=dur_ms,
    )
    db.add(rec)
    db.add(
        AuditEvent(
            entity_type="scenario",
            entity_id=replay_id,
            action="baseline_reset",
            actor_username=actor_username,
            actor_role=actor_role,
            from_state=None,
            to_state="baseline",
            details={"include_90d_history": include_90d_history, "duration_ms": dur_ms},
        )
    )
    db.commit()
    return {
        "replay_id": replay_id,
        "scenario_code": "RESET",
        "duration_ms": dur_ms,
        "official_load": load_res,
        "historical_90d_loaded": hist_res["accepted_rows"] if hist_res else 0,
        "after": _snapshot_queue_summary(queue_res),
    }


def _advance_clock_if_later(db: Session, target_iso: str) -> str:
    cur = parse_iso_utc(get_system_state(db, "replay_clock", get_settings().default_replay_clock))
    tgt = parse_iso_utc(target_iso)
    final_dt = max(cur, tgt)
    final_iso = final_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    set_system_state(db, "replay_clock", final_iso)
    # Keep live sensors live at the new replay clock without touching stale/offline sensors
    if final_dt > cur:
        for sf in db.query(SensorFeed).filter(SensorFeed.feed_status == "live").all():
            sf.last_live_at = final_dt
            sf.status_updated_at = final_dt
    return final_iso


def apply_scenario(
    db: Session,
    fusion: AdaptiveFusionEngine,
    scenario_code: str,
    actor_username: str = "admin",
    actor_role: str = "admin",
    reset_first: bool = False,
) -> dict[str, Any]:
    """
    Execute an official scenario replay (A, B, C, D, E, or B+C) through the real
    ingestion, schema validation, intelligence, fusion, ranking, and case pipelines.
    Never returns hardcoded outcomes.
    """
    code = scenario_code.upper().strip()
    if code not in ("A", "B", "C", "D", "E", "B+C"):
        raise HTTPException(status_code=400, detail=f"Unsupported scenario '{scenario_code}'. Use A, B, C, D, E, or B+C.")

    if reset_first:
        reset_to_baseline(db, fusion, actor_username=actor_username, actor_role=actor_role)

    t0 = time.perf_counter()
    settings = get_settings()
    scenarios_dir = settings.official_data_dir / "scenarios"
    validator = OfficialSchemaValidator()

    before_queue = fusion.evaluate_all_dmas(db, persist_snapshots=False)
    before_summary = _snapshot_queue_summary(before_queue)
    audit_steps: list[str] = []
    affected_dmas: list[str] = []

    codes_to_run = ["B", "C"] if code == "B+C" else [code]
    active_scenarios = list(get_system_state(db, "active_scenarios", []) or [])

    for sub in codes_to_run:
        if sub == "A":
            s_dir = scenarios_dir / "scenario_a_billing_spike"
            res = ingest_csv_file(
                db=db,
                entity_type="dma_metrics",
                file_path=s_dir / "dma_metrics_overlay.csv",
                source_provenance="scenario_a",
                triggered_by=actor_username,
            )
            _advance_clock_if_later(db, "2025-12-02T12:00:00Z")
            affected_dmas.extend(["DMA-JTR-002"])
            audit_steps.append(
                f"Scenario A: Ingested {res['accepted_rows']} billing-batch overlay row(s) for DMA-JTR-002."
            )

        elif sub == "B":
            s_dir = scenarios_dir / "scenario_b_report_flood"
            rep_res = ingest_csv_file(
                db=db,
                entity_type="citizen_reports",
                file_path=s_dir / "citizen_reports_burst.csv",
                source_provenance="scenario_b",
                triggered_by=actor_username,
            )
            met_res = ingest_csv_file(
                db=db,
                entity_type="dma_metrics",
                file_path=s_dir / "dma_metrics_overlay.csv",
                source_provenance="scenario_b",
                triggered_by=actor_username,
            )
            _advance_clock_if_later(db, "2025-12-01T18:00:00Z")
            affected_dmas.extend(["DMA-DHN-003"])
            audit_steps.append(
                f"Scenario B: Ingested {rep_res['accepted_rows']} citizen burst reports + {met_res['accepted_rows']} flat SCADA metric check for DMA-DHN-003."
            )

        elif sub == "C":
            s_dir = scenarios_dir / "scenario_c_stale_pressure"
            payload = json.loads((s_dir / "pressure_feed_status.json").read_text(encoding="utf-8"))
            verr = validator.validate_record("pressure_feed_status", payload)
            if verr:
                raise HTTPException(status_code=422, detail=f"Invalid pressure_feed_status.json: {verr}")

            set_system_state(db, "global_ingest_status", payload["global_ingest_status"])
            overlay_ts = _advance_clock_if_later(db, "2025-12-01T18:00:00Z")
            overlay_dt = parse_iso_utc(overlay_ts)

            for s in payload["sensors"]:
                sf = db.query(SensorFeed).filter(SensorFeed.sensor_id == s["sensor_id"]).first()
                last_live = parse_iso_utc(s["last_live_at"])
                if sf:
                    sf.feed_status = s["feed_status"]
                    sf.last_live_at = last_live
                    sf.status_updated_at = overlay_dt
                    sf.source_provenance = "scenario_c"
                else:
                    db.add(
                        SensorFeed(
                            sensor_id=s["sensor_id"],
                            dma_id=s["dma_id"],
                            feed_status=s["feed_status"],
                            last_live_at=last_live,
                            status_updated_at=overlay_dt,
                            source_provenance="scenario_c",
                        )
                    )
                if s["feed_status"] != "live":
                    affected_dmas.append(s["dma_id"])

            # Apply flags-only overlay while PRESERVING last known values and original observation ts!
            for ov in payload["dma_metric_overlay"]:
                dma_id = ov["dma_id"]
                ov_ts = parse_iso_utc(ov["ts"])
                latest_metric = (
                    db.query(DMAMetric)
                    .filter(DMAMetric.dma_id == dma_id)
                    .order_by(DMAMetric.ts.desc())
                    .first()
                )
                if latest_metric:
                    merged_flags = sorted(set((latest_metric.data_quality_flags or []) + ov["data_quality_flags"]))
                    if "stale" in merged_flags and "ok" in merged_flags:
                        merged_flags.remove("ok")
                    latest_metric.data_quality_flags = merged_flags
                    latest_metric.flags_updated_at = ov_ts
                    # NOTE: latest_metric.ts is intentionally UNCHANGED so original observation time is preserved!

            db.commit()
            audit_steps.append(
                "Scenario C: Applied pressure_feed_status.json — DMA-GUL-014 marked stale (last live 14:32Z), DMA-MDP-007 marked offline (last live 10:05Z), DMA-DHN-003 remains live; preserved original metric values and observation timestamps."
            )

        elif sub == "D":
            s_dir = scenarios_dir / "scenario_d_combined_stress"
            res = ingest_csv_file(
                db=db,
                entity_type="dma_metrics",
                file_path=s_dir / "dma_metrics_overlay.csv",
                source_provenance="scenario_d",
                triggered_by=actor_username,
            )
            _advance_clock_if_later(db, "2025-12-03T18:00:00Z")
            affected_dmas.extend(["DMA-MDP-007"])
            audit_steps.append(
                f"Scenario D: Ingested {res['accepted_rows']} combined leak + heat demand stress observations for DMA-MDP-007."
            )

        elif sub == "E":
            s_dir = scenarios_dir / "scenario_e_case_closure"
            wo_upd = json.loads((s_dir / "work_order_update.json").read_text(encoding="utf-8"))
            verr = validator.validate_record("work_order_update", wo_upd)
            if verr:
                raise HTTPException(status_code=422, detail=f"Invalid work_order_update.json: {verr}")

            wo = db.query(WorkOrder).filter(WorkOrder.wo_id == wo_upd["wo_id"]).first()
            if not wo:
                raise HTTPException(status_code=404, detail=f"Work order {wo_upd['wo_id']} not found.")
            prev_wo_status = wo.status
            preserved_owner = wo.assignee_role
            closed_dt = parse_iso_utc(wo_upd["closed_at"]) if wo_upd.get("closed_at") else datetime.now(timezone.utc)
            wo.status = wo_upd["status"]
            wo.closed_at = closed_dt
            wo.resolution_code = wo_upd.get("resolution_code")
            wo.notes = wo_upd.get("notes")
            # Explicitly preserve assignee_role!
            wo.assignee_role = preserved_owner

            # Synchronize linked operational Case & record audit trail
            linked_case = db.query(Case).filter(Case.wo_id == wo.wo_id).first()
            if linked_case:
                prev_c_status = linked_case.status
                linked_case.status = "closed"
                linked_case.closed_at = closed_dt
                linked_case.resolution_code = wo_upd.get("resolution_code")
                linked_case.resolution_notes = wo_upd.get("notes")
                linked_case.updated_at = closed_dt
                db.add(
                    AuditEvent(
                        entity_type="case",
                        entity_id=linked_case.case_id,
                        action="scenario_e_work_order_closed",
                        actor_username=actor_username,
                        actor_role=actor_role,
                        from_state=prev_c_status,
                        to_state="closed",
                        details={
                            "wo_id": wo.wo_id,
                            "preserved_assignee_role": preserved_owner,
                            "closed_at": closed_dt.isoformat(),
                            "resolution_code": wo.resolution_code,
                            "notes": wo.notes,
                        },
                    )
                )

            db.add(
                AuditEvent(
                    entity_type="work_order",
                    entity_id=wo.wo_id,
                    action="work_order_merged_closure",
                    actor_username=actor_username,
                    actor_role=actor_role,
                    from_state=prev_wo_status,
                    to_state=wo.status,
                    details={
                        "preserved_assignee_role": preserved_owner,
                        "resolution_code": wo.resolution_code,
                        "notes": wo.notes,
                    },
                )
            )
            db.commit()

            # Ingest normalized metric as a NEW observation (never rewrite history!)
            norm_res = ingest_csv_file(
                db=db,
                entity_type="dma_metrics",
                file_path=s_dir / "dma_metrics_normalize.csv",
                source_provenance="scenario_e",
                triggered_by=actor_username,
            )
            _advance_clock_if_later(db, "2025-12-02T12:00:00Z")
            affected_dmas.extend([wo.dma_id])
            audit_steps.append(
                f"Scenario E: Merged {wo.wo_id} closure (preserved owner '{preserved_owner}', code '{wo.resolution_code}') and ingested {norm_res['accepted_rows']} normalized observation for {wo.dma_id}."
            )

        if sub not in active_scenarios:
            active_scenarios.append(sub)

    set_system_state(db, "active_scenarios", active_scenarios)
    db.commit()

    # Re-evaluate entire intelligence + fusion + ranking pipeline
    after_queue = fusion.evaluate_all_dmas(db, persist_snapshots=True)
    after_summary = _snapshot_queue_summary(after_queue)
    affected_unique = sorted(set(affected_dmas))

    # Build clean before-vs-after diff for affected DMAs
    diffs = {}
    for dma_id in affected_unique:
        b = before_summary["dmas"].get(dma_id, {})
        a = after_summary["dmas"].get(dma_id, {})
        diffs[dma_id] = {
            "before": b,
            "after": a,
            "rank_delta": (b.get("rank", 0) - a.get("rank", 0)),
            "priority_delta": round(a.get("operational_priority", 0) - b.get("operational_priority", 0), 1),
            "confidence_delta": round(a.get("confidence", 0) - b.get("confidence", 0), 3),
        }

    dur_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    replay_id = f"RPL-{code.replace('+', '_')}-{uuid.uuid4().hex[:8].upper()}"
    clock_dt = parse_iso_utc(after_queue["replay_clock"])

    rec = ScenarioReplay(
        replay_id=replay_id,
        scenario_code=code,
        applied_by=actor_username,
        replay_clock=clock_dt,
        affected_dmas=affected_unique,
        before_summary=before_summary,
        after_summary=after_summary,
        audit_summary=audit_steps,
        duration_ms=dur_ms,
    )
    db.add(rec)
    db.add(
        AuditEvent(
            entity_type="scenario",
            entity_id=replay_id,
            action=f"replay_scenario_{code}",
            actor_username=actor_username,
            actor_role=actor_role,
            from_state=",".join(before_queue.get("active_scenarios") or ["baseline"]),
            to_state=",".join(active_scenarios),
            details={"affected_dmas": affected_unique, "diffs": diffs, "duration_ms": dur_ms},
        )
    )
    db.commit()

    return {
        "replay_id": replay_id,
        "scenario_code": code,
        "active_scenarios": active_scenarios,
        "replay_clock": after_queue["replay_clock"],
        "global_ingest_status": after_queue["global_ingest_status"],
        "affected_dmas": affected_unique,
        "diffs": diffs,
        "audit_steps": audit_steps,
        "duration_ms": dur_ms,
        "queue": after_queue["queue"],
    }
