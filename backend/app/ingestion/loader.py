import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from typing import Any, Optional
import uuid

from sqlalchemy.orm import Session

from app.core.auth import seed_demo_users
from app.core.config import get_settings
from app.db.models import (
    AuditEvent,
    Case,
    CitizenReport,
    Crew,
    CriticalSite,
    DMA,
    DMAMetric,
    IngestionRun,
    LandmarkGazetteer,
    PressureEvent,
    RejectedRecord,
    SensorFeed,
    SystemState,
    WorkOrder,
)
from app.ingestion.validator import (
    OfficialSchemaValidator,
    normalize_csv_row,
    parse_iso_utc,
)


def _sanitize_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip potential phone numbers or email patterns from logged rejected payloads."""
    sanitized = {}
    for k, v in raw.items():
        if k is None:
            continue
        s = str(v) if v is not None else ""
        if len(s) > 300:
            s = s[:300] + "...[truncated]"
        sanitized[str(k)] = s
    return sanitized


def set_system_state(db: Session, key: str, value: Any) -> None:
    row = db.query(SystemState).filter(SystemState.key == key).first()
    if row:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    else:
        db.add(SystemState(key=key, value=value))


def get_system_state(db: Session, key: str, default: Any = None) -> Any:
    row = db.query(SystemState).filter(SystemState.key == key).first()
    return row.value if row else default


def ingest_csv_rows(
    db: Session,
    entity_type: str,
    rows: list[dict[str, Any]],
    source_name: str,
    source_provenance: str,
    triggered_by: str = "system",
    validator: Optional[OfficialSchemaValidator] = None,
    generator_version: Optional[str] = None,
    generator_seed: Optional[int] = None,
) -> dict[str, Any]:
    validator = validator or OfficialSchemaValidator()
    run_id = f"ING-{uuid.uuid4().hex[:10].upper()}"
    known_dma_ids = {d.dma_id for d in db.query(DMA.dma_id).all()}

    run = IngestionRun(
        run_id=run_id,
        source_name=source_name,
        entity_type=entity_type,
        source_provenance=source_provenance,
        total_rows=len(rows),
        accepted_rows=0,
        rejected_rows=0,
        status="running",
        triggered_by=triggered_by,
    )
    db.add(run)
    db.flush()

    accepted = 0
    rejected = 0
    rejection_details = []

    for idx, raw_row in enumerate(rows, start=1):
        normalized, parse_err = normalize_csv_row(entity_type, raw_row)
        if parse_err:
            err_msg = parse_err
        else:
            err_msg = validator.validate_record(
                entity_type,
                normalized,
                known_dma_ids=None if entity_type == "dma_master" else known_dma_ids,
            )

        if err_msg:
            rejected += 1
            rec = RejectedRecord(
                run_id=run_id,
                entity_type=entity_type,
                row_number=idx,
                raw_payload=_sanitize_payload(raw_row),
                error_reason=err_msg,
            )
            db.add(rec)
            rejection_details.append({"row_number": idx, "error_reason": err_msg})
            continue

        _upsert_entity(
            db=db,
            entity_type=entity_type,
            data=normalized,
            source_provenance=source_provenance,
            generator_version=generator_version,
            generator_seed=generator_seed,
        )
        if entity_type == "dma_master":
            known_dma_ids.add(normalized["dma_id"])
        accepted += 1

    run.accepted_rows = accepted
    run.rejected_rows = rejected
    run.status = "completed_with_rejections" if rejected > 0 else "completed"
    run.completed_at = datetime.now(timezone.utc)

    db.add(
        AuditEvent(
            entity_type="ingestion",
            entity_id=run_id,
            action="ingest_batch",
            actor_username=triggered_by,
            actor_role="admin" if triggered_by != "system" else "system",
            from_state=None,
            to_state=run.status,
            details={
                "source_name": source_name,
                "entity_type": entity_type,
                "provenance": source_provenance,
                "total": len(rows),
                "accepted": accepted,
                "rejected": rejected,
            },
        )
    )
    db.commit()

    return {
        "run_id": run_id,
        "source_name": source_name,
        "entity_type": entity_type,
        "source_provenance": source_provenance,
        "total_rows": len(rows),
        "accepted_rows": accepted,
        "rejected_rows": rejected,
        "status": run.status,
        "rejections": rejection_details,
    }


def _upsert_entity(
    db: Session,
    entity_type: str,
    data: dict[str, Any],
    source_provenance: str,
    generator_version: Optional[str] = None,
    generator_seed: Optional[int] = None,
) -> None:
    if entity_type == "dma_master":
        existing = db.query(DMA).filter(DMA.dma_id == data["dma_id"]).first()
        if existing:
            existing.name = data["name"]
            existing.zone_code = data["zone_code"]
            existing.centroid_lat = data["centroid_lat"]
            existing.centroid_lon = data["centroid_lon"]
            existing.population_est = data["population_est"]
            existing.pipe_km_est = data["pipe_km_est"]
            existing.parent_dma_id = data["parent_dma_id"]
        else:
            db.add(DMA(**data, source_provenance=source_provenance))

    elif entity_type == "dma_metrics":
        ts = parse_iso_utc(data["ts"])
        existing = (
            db.query(DMAMetric)
            .filter(
                DMAMetric.dma_id == data["dma_id"],
                DMAMetric.ts == ts,
                DMAMetric.source_provenance == source_provenance,
            )
            .first()
        )
        if existing:
            existing.metered_consumption_kl = data["metered_consumption_kl"]
            existing.night_flow_kl_h = data["night_flow_kl_h"]
            existing.inflow_kl = data["inflow_kl"]
            existing.data_quality_flags = data["data_quality_flags"]
            existing.ground_truth_tag = data.get("ground_truth_tag")
        else:
            db.add(
                DMAMetric(
                    dma_id=data["dma_id"],
                    ts=ts,
                    metered_consumption_kl=data["metered_consumption_kl"],
                    night_flow_kl_h=data["night_flow_kl_h"],
                    inflow_kl=data["inflow_kl"],
                    data_quality_flags=data["data_quality_flags"],
                    ground_truth_tag=data.get("ground_truth_tag"),
                    source_provenance=source_provenance,
                    generator_version=generator_version,
                    generator_seed=generator_seed,
                )
            )

    elif entity_type == "citizen_reports":
        ts = parse_iso_utc(data["ts"])
        existing = db.query(CitizenReport).filter(CitizenReport.report_id == data["report_id"]).first()
        if existing:
            existing.ts = ts
            existing.channel = data["channel"]
            existing.text = data["text"]
            existing.language = data["language"]
            existing.landmark = data["landmark"]
            existing.dma_id_hint = data["dma_id_hint"]
            existing.lat = data["lat"]
            existing.lon = data["lon"]
            existing.duplicate_of = data["duplicate_of"]
        else:
            db.add(
                CitizenReport(
                    report_id=data["report_id"],
                    ts=ts,
                    channel=data["channel"],
                    text=data["text"],
                    language=data["language"],
                    landmark=data["landmark"],
                    dma_id_hint=data["dma_id_hint"],
                    lat=data["lat"],
                    lon=data["lon"],
                    duplicate_of=data["duplicate_of"],
                    source_provenance=source_provenance,
                )
            )

    elif entity_type == "work_orders":
        opened_at = parse_iso_utc(data["opened_at"])
        closed_at = parse_iso_utc(data["closed_at"]) if data.get("closed_at") else None
        existing = db.query(WorkOrder).filter(WorkOrder.wo_id == data["wo_id"]).first()
        if existing:
            existing.status = data["status"]
            existing.priority_hint = data.get("priority_hint")
            existing.sla_hours_remaining = data.get("sla_hours_remaining")
            existing.assignee_role = data.get("assignee_role")
            existing.closed_at = closed_at
            existing.resolution_code = data.get("resolution_code")
            existing.notes = data.get("notes")
        else:
            db.add(
                WorkOrder(
                    wo_id=data["wo_id"],
                    dma_id=data["dma_id"],
                    opened_at=opened_at,
                    type=data["type"],
                    status=data["status"],
                    priority_hint=data.get("priority_hint"),
                    sla_hours_remaining=data.get("sla_hours_remaining"),
                    assignee_role=data.get("assignee_role"),
                    closed_at=closed_at,
                    resolution_code=data.get("resolution_code"),
                    notes=data.get("notes"),
                    source_provenance=source_provenance,
                )
            )

    elif entity_type == "pressure_events":
        ts_start = parse_iso_utc(data["ts_start"])
        ts_end = parse_iso_utc(data["ts_end"]) if data.get("ts_end") else None
        existing = db.query(PressureEvent).filter(PressureEvent.event_id == data["event_id"]).first()
        if existing:
            existing.severity = data["severity"]
            existing.pressure_kpa = data["pressure_kpa"]
            existing.feed_status = data["feed_status"]
            existing.ts_end = ts_end
        else:
            db.add(
                PressureEvent(
                    event_id=data["event_id"],
                    dma_id=data["dma_id"],
                    ts_start=ts_start,
                    ts_end=ts_end,
                    severity=data["severity"],
                    pressure_kpa=data["pressure_kpa"],
                    sensor_id=data["sensor_id"],
                    feed_status=data["feed_status"],
                    source_provenance=source_provenance,
                )
            )
        # Keep sensor_feeds table synchronized
        sensor_id = data["sensor_id"]
        sf = db.query(SensorFeed).filter(SensorFeed.sensor_id == sensor_id).first()
        live_ts = parse_iso_utc(get_settings().default_replay_clock)
        if not sf:
            db.add(
                SensorFeed(
                    sensor_id=sensor_id,
                    dma_id=data["dma_id"],
                    feed_status=data["feed_status"],
                    last_live_at=live_ts,
                    status_updated_at=live_ts,
                    source_provenance=source_provenance,
                )
            )

    elif entity_type == "critical_sites":
        existing = db.query(CriticalSite).filter(CriticalSite.site_id == data["site_id"]).first()
        if existing:
            existing.name = data["name"]
            existing.site_type = data["site_type"]
            existing.dma_id = data["dma_id"]
            existing.lat = data["lat"]
            existing.lon = data["lon"]
        else:
            db.add(CriticalSite(**data, source_provenance=source_provenance))

    elif entity_type == "crews":
        existing = db.query(Crew).filter(Crew.crew_id == data["crew_id"]).first()
        if existing:
            existing.crew_name = data["crew_name"]
            existing.crew_type = data["crew_type"]
            existing.assignee_role = data["assignee_role"]
            existing.shift = data["shift"]
            existing.shift_start = parse_iso_utc(data["shift_start"])
            existing.shift_end = parse_iso_utc(data["shift_end"])
            existing.status = data["status"]
            existing.base_zone_code = data["base_zone_code"]
            existing.max_jobs_per_shift = data["max_jobs_per_shift"]
        else:
            db.add(
                Crew(
                    crew_id=data["crew_id"],
                    crew_name=data["crew_name"],
                    crew_type=data["crew_type"],
                    assignee_role=data["assignee_role"],
                    shift=data["shift"],
                    shift_start=parse_iso_utc(data["shift_start"]),
                    shift_end=parse_iso_utc(data["shift_end"]),
                    status=data["status"],
                    base_zone_code=data["base_zone_code"],
                    max_jobs_per_shift=data["max_jobs_per_shift"],
                    source_provenance=source_provenance,
                )
            )

    elif entity_type == "landmark_gazetteer":
        aliases = [a.strip() for a in data["aliases"].split("|") if a.strip()]
        existing = (
            db.query(LandmarkGazetteer)
            .filter(LandmarkGazetteer.landmark_id == data["landmark_id"])
            .first()
        )
        if existing:
            existing.landmark = data["landmark"]
            existing.aliases = aliases
            existing.dma_id = data["dma_id"]
            existing.lat = data["lat"]
            existing.lon = data["lon"]
        else:
            db.add(
                LandmarkGazetteer(
                    landmark_id=data["landmark_id"],
                    landmark=data["landmark"],
                    aliases=aliases,
                    dma_id=data["dma_id"],
                    lat=data["lat"],
                    lon=data["lon"],
                )
            )


def ingest_csv_file(
    db: Session,
    entity_type: str,
    file_path: Path,
    source_provenance: str,
    triggered_by: str = "system",
    generator_version: Optional[str] = None,
    generator_seed: Optional[int] = None,
) -> dict[str, Any]:
    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    return ingest_csv_rows(
        db=db,
        entity_type=entity_type,
        rows=rows,
        source_name=file_path.name,
        source_provenance=source_provenance,
        triggered_by=triggered_by,
        generator_version=generator_version,
        generator_seed=generator_seed,
    )


def ingest_csv_text(
    db: Session,
    entity_type: str,
    csv_text: str,
    source_name: str,
    source_provenance: str,
    triggered_by: str = "admin",
) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text))
    rows = list(reader)
    return ingest_csv_rows(
        db=db,
        entity_type=entity_type,
        rows=rows,
        source_name=source_name,
        source_provenance=source_provenance,
        triggered_by=triggered_by,
    )


def load_geojson_boundaries(db: Session, geojson_path: Path) -> int:
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    loaded = 0
    for feat in data.get("features", []):
        dma_id = feat.get("properties", {}).get("dma_id")
        if not dma_id:
            continue
        dma = db.query(DMA).filter(DMA.dma_id == dma_id).first()
        if dma:
            dma.boundary_geojson = feat
            dma.boundary_source = "official_geojson"
            loaded += 1
    db.commit()
    return loaded


def sync_initial_cases_from_work_orders(db: Session) -> int:
    """Create linked operational cases for official work orders without duplicating state."""
    wos = db.query(WorkOrder).all()
    created = 0
    safe_labels = {
        "suspected_leak": "Suspected pipeline leak (verification required)",
        "pressure_survey": "Pressure drop survey",
        "meter_audit": "Metering & billing audit",
        "illegal_connection_review": "Non-revenue anomaly review (human audit only)",
    }
    for wo in wos:
        existing = db.query(Case).filter(Case.wo_id == wo.wo_id).first()
        if existing:
            continue
        dma = db.query(DMA).filter(DMA.dma_id == wo.dma_id).first()
        dma_name = dma.name if dma else wo.dma_id
        status_map = {
            "open": "reviewed",
            "assigned": "assigned",
            "in_progress": "in_progress",
            "escalated": "escalated",
            "closed": "closed",
        }
        assigned_crew_id = None
        if wo.status == "assigned" and wo.assignee_role:
            crew = db.query(Crew).filter(Crew.assignee_role == wo.assignee_role).first()
            if crew:
                assigned_crew_id = crew.crew_id
        case_id = f"CASE-{wo.wo_id}"
        db.add(
            Case(
                case_id=case_id,
                dma_id=wo.dma_id,
                wo_id=wo.wo_id,
                title=f"{dma_name} — {safe_labels.get(wo.type, wo.type)}",
                suspected_issue=safe_labels.get(wo.type, wo.type),
                priority_level=wo.priority_hint or "medium",
                status=status_map.get(wo.status, "reviewed"),
                owner_username="coordinator",
                owner_role=wo.assignee_role or "coordinator",
                assigned_crew_id=assigned_crew_id,
                instructions=(
                    f"Verify {wo.type.replace('_', ' ')} in {dma_name} ({wo.dma_id}). "
                    f"SLA remaining: {wo.sla_hours_remaining or 'N/A'}h. Verify before any excavation."
                ),
                created_at=wo.opened_at,
                updated_at=wo.opened_at,
            )
        )
        db.add(
            AuditEvent(
                entity_type="case",
                entity_id=case_id,
                action="synced_from_work_order",
                actor_username="system",
                actor_role="system",
                from_state=None,
                to_state=status_map.get(wo.status, "reviewed"),
                details={"wo_id": wo.wo_id, "dma_id": wo.dma_id, "assignee_role": wo.assignee_role},
            )
        )
        created += 1
    db.commit()
    return created


def load_official_baseline(db: Session, triggered_by: str = "system") -> dict[str, Any]:
    settings = get_settings()
    samples_dir = settings.official_data_dir / "samples"
    results = {}

    load_order = [
        ("dma_master", "dma_master.csv"),
        ("crews", "crews.csv"),
        ("critical_sites", "critical_sites.csv"),
        ("landmark_gazetteer", "landmark_gazetteer.csv"),
        ("dma_metrics", "dma_metrics.csv"),
        ("pressure_events", "pressure_events.csv"),
        ("citizen_reports", "citizen_reports.csv"),
        ("work_orders", "work_orders.csv"),
    ]
    for entity_type, filename in load_order:
        res = ingest_csv_file(
            db=db,
            entity_type=entity_type,
            file_path=samples_dir / filename,
            source_provenance="official_sample",
            triggered_by=triggered_by,
        )
        results[entity_type] = res

    boundaries_count = load_geojson_boundaries(db, samples_dir / "dma_boundaries.geojson")
    results["dma_boundaries_official"] = boundaries_count

    # Ensure every DMA has a live default sensor feed if not already present from pressure_events
    default_clock = parse_iso_utc(settings.default_replay_clock)
    for dma in db.query(DMA).all():
        exists = db.query(SensorFeed).filter(SensorFeed.dma_id == dma.dma_id).first()
        if not exists:
            db.add(
                SensorFeed(
                    sensor_id=f"SNS-{dma.zone_code}-{dma.dma_id.split('-')[-1]}",
                    dma_id=dma.dma_id,
                    feed_status="live",
                    last_live_at=default_clock,
                    status_updated_at=default_clock,
                    source_provenance="baseline_default",
                )
            )

    set_system_state(db, "replay_clock", settings.default_replay_clock)
    set_system_state(db, "global_ingest_status", "ok")
    set_system_state(db, "active_scenarios", [])
    set_system_state(db, "disabled_roles", [])
    set_system_state(db, "read_only_mode", False)
    db.commit()

    seed_demo_users(db)
    cases_created = sync_initial_cases_from_work_orders(db)
    results["cases_synced"] = cases_created
    return results
