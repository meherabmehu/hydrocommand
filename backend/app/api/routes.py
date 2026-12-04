import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import threading
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import (
    DEMO_ACCOUNTS,
    create_access_token,
    get_current_user,
    require_roles,
    verify_password,
)
from app.core.config import get_settings
from app.core.observability import (
    DEGRADED_DMAS_GAUGE,
    FALLBACK_ACTIVATIONS_TOTAL,
    INGEST_REJECTED_TOTAL,
    SCENARIO_REPLAYS_TOTAL,
    log_json,
    telemetry,
)
from app.db.database import get_db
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
    PressureEvent,
    RejectedRecord,
    ScenarioReplay,
    SensorFeed,
    User,
    WorkOrder,
)
from app.fusion.engine import AdaptiveFusionEngine, POLICY_VERSION
from app.ingestion.loader import (
    get_system_state,
    ingest_csv_file,
    ingest_csv_text,
    set_system_state,
)
from app.scenarios.replay import apply_scenario, reset_to_baseline
from app.services.case_service import (
    assign_crew_to_case,
    create_case,
    submit_field_finding,
    transition_case_status,
)

router = APIRouter(prefix="/api/v1")
fusion_engine = AdaptiveFusionEngine()

# Thread-safe short cache for evaluated queue (invalidated on any mutation, scenario, or toggle)
_queue_lock = threading.Lock()
_cached_queue: Optional[dict[str, Any]] = None


def invalidate_queue_cache():
    global _cached_queue
    with _queue_lock:
        _cached_queue = None


def get_evaluated_queue(db: Session, force_refresh: bool = False) -> dict[str, Any]:
    global _cached_queue
    with _queue_lock:
        if not force_refresh and _cached_queue is not None:
            return _cached_queue
        result = fusion_engine.evaluate_all_dmas(db, persist_snapshots=False)
        degraded_cnt = sum(1 for q in result["queue"] if q["degraded_mode"])
        DEGRADED_DMAS_GAUGE.set(degraded_cnt)
        if result["disabled_roles"]:
            FALLBACK_ACTIVATIONS_TOTAL.inc()
            telemetry.fallback_count += 1
        _cached_queue = result
        return result


# -------------------- Request Schemas --------------------
class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=128)


class CreateCaseRequest(BaseModel):
    dma_id: str
    title: str = Field(..., min_length=3, max_length=200)
    suspected_issue: str = Field(..., min_length=2, max_length=128)
    priority_level: str = "medium"
    instructions: Optional[str] = None


class AssignCrewRequest(BaseModel):
    crew_id: str
    instructions: Optional[str] = None
    human_approved: bool = True


class TransitionCaseRequest(BaseModel):
    target_status: str
    notes: Optional[str] = None
    resolution_code: Optional[str] = None


class FieldFindingRequest(BaseModel):
    leak_found: str
    pressure_issue_observed: bool = False
    visible_water: bool = False
    additional_inspection_required: bool = False
    recommended_status: str
    notes: Optional[str] = None


class LocationOverrideRequest(BaseModel):
    dma_id: Optional[str] = None
    reason: str = Field(..., min_length=3, max_length=300)


class ResilienceToggleRequest(BaseModel):
    disabled_roles: Optional[list[str]] = None
    read_only_mode: Optional[bool] = None


class ReplayRequest(BaseModel):
    reset_first: bool = False


# -------------------- Auth & Public Endpoints --------------------
@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = (
        db.query(User)
        .filter((User.username == ident) | (User.email == ident))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")
    token = create_access_token(user)
    default_routes = {
        "coordinator": "/coordinator/dashboard",
        "field_crew": "/crew/tasks",
        "nrw_analyst": "/analyst/analytics",
        "admin": "/admin/health",
    }
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "crew_id": user.crew_id,
            "is_demo": user.is_demo,
            "default_route": default_routes.get(user.role, "/coordinator/dashboard"),
        },
    }


@router.post("/auth/demo/{workspace_key}")
def demo_login(workspace_key: str, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.enable_demo_accounts:
        raise HTTPException(status_code=403, detail="Competition demo access is disabled.")
    key_map = {
        "coordinator": "coordinator",
        "field_crew": "crew_night_1",
        "crew_night_1": "crew_night_1",
        "crew_night_2": "crew_night_2",
        "nrw_analyst": "analyst",
        "analyst": "analyst",
        "admin": "admin",
    }
    username = key_map.get(workspace_key.lower())
    if not username:
        raise HTTPException(status_code=404, detail=f"Unknown demo workspace '{workspace_key}'.")
    user = db.query(User).filter(User.username == username, User.is_demo.is_(True)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Demo account not initialized.")
    token = create_access_token(user)
    default_routes = {
        "coordinator": "/coordinator/dashboard",
        "field_crew": "/crew/tasks",
        "nrw_analyst": "/analyst/analytics",
        "admin": "/admin/health",
    }
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "crew_id": user.crew_id,
            "is_demo": True,
            "default_route": default_routes.get(user.role, "/coordinator/dashboard"),
        },
    }


@router.get("/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "username": current_user.username,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "crew_id": current_user.crew_id,
        "is_demo": current_user.is_demo,
    }


@router.get("/public/summary")
def public_summary(db: Session = Depends(get_db)):
    dmas_count = db.query(DMA).count()
    sites_count = db.query(CriticalSite).count()
    crews_count = db.query(Crew).count()
    return {
        "platform": "HydroCommand",
        "dmas_monitored": dmas_count,
        "critical_sites_tracked": sites_count,
        "field_crews_configured": crews_count,
        "intelligence_modules": 4,
        "policy_version": POLICY_VERSION,
        "global_ingest_status": get_system_state(db, "global_ingest_status", "ok"),
        "demo_workspaces": [
            {
                "key": acc["role"] if acc["username"] != "crew_night_2" else "crew_night_2",
                "label": acc["full_name"],
                "role": acc["role"],
                "default_route": acc["default_route"],
            }
            for acc in DEMO_ACCOUNTS
            if acc["username"] != "crew_night_2"
        ],
    }


# -------------------- Coordinator Dashboard, Queue & Map --------------------
@router.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_data = get_evaluated_queue(db)
    queue = q_data["queue"]
    open_cases = db.query(Case).filter(Case.status != "closed").all()
    open_wos = db.query(WorkOrder).filter(WorkOrder.status != "closed").all()
    crews = db.query(Crew).all()
    avail_crews = [c for c in crews if c.status == "available"]
    recent_audits = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(8).all()
    critical_sites = db.query(CriticalSite).all()

    high_priority = [i for i in queue if i["risk_level"] == "high"]
    degraded_dmas = [i for i in queue if i["degraded_mode"]]
    conflict_dmas = [i for i in queue if i["conflict_detected"]]

    return {
        "replay_clock": q_data["replay_clock"],
        "global_ingest_status": q_data["global_ingest_status"],
        "active_scenarios": q_data["active_scenarios"],
        "disabled_roles": q_data["disabled_roles"],
        "policy_version": q_data["policy_version"],
        "kpis": {
            "high_priority_dmas": len(high_priority),
            "dmas_monitored": len(queue),
            "open_work_orders": len(open_wos),
            "open_cases": len(open_cases),
            "available_crews": len(avail_crews),
            "total_crews": len(crews),
            "degraded_dmas": len(degraded_dmas),
            "conflict_dmas": len(conflict_dmas),
        },
        "needs_attention": queue[:5],
        "freshness_warnings": [
            {
                "dma_id": i["dma_id"],
                "dma_name": i["dma_name"],
                "sensor_id": i["data_freshness"]["sensor_id"],
                "feed_status": i["data_freshness"]["feed_status"],
                "last_live_at": i["data_freshness"]["last_live_at"],
                "staleness_minutes": i["data_freshness"]["staleness_minutes"],
            }
            for i in queue
            if i["data_freshness"]["feed_status"] != "live" or i["degraded_mode"]
        ],
        "critical_sites_at_risk": [
            {
                "site_id": s.site_id,
                "name": s.name,
                "site_type": s.site_type,
                "dma_id": s.dma_id,
                "dma_risk": next((i["risk_level"] for i in queue if i["dma_id"] == s.dma_id), "low"),
            }
            for s in critical_sites
        ],
        "recent_updates": [
            {
                "id": a.id,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "action": a.action,
                "actor_username": a.actor_username,
                "actor_role": a.actor_role,
                "from_state": a.from_state,
                "to_state": a.to_state,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in recent_audits
        ],
    }


@router.get("/queue")
def get_priority_queue(
    risk_level: Optional[str] = Query(None),
    issue: Optional[str] = Query(None),
    refresh: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_evaluated_queue(db, force_refresh=refresh)
    items = data["queue"]
    if risk_level and risk_level != "all":
        items = [i for i in items if i["risk_level"] == risk_level]
    if issue and issue != "all":
        items = [i for i in items if i["suspected_issue"] == issue]

    # Attach existing open case_id per DMA if present
    cases = db.query(Case).filter(Case.status != "closed").all()
    case_by_dma = {c.dma_id: {"case_id": c.case_id, "status": c.status, "assigned_crew_id": c.assigned_crew_id} for c in cases}
    enriched = [{**i, "active_case": case_by_dma.get(i["dma_id"])} for i in items]
    return {**data, "queue": enriched}


@router.get("/queue/{dma_id}")
def get_dma_queue_detail(
    dma_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_evaluated_queue(db)
    item = next((i for i in data["queue"] if i["dma_id"] == dma_id), None)
    if not item:
        raise HTTPException(status_code=404, detail=f"DMA '{dma_id}' not found.")
    cases = db.query(Case).filter(Case.dma_id == dma_id).order_by(Case.updated_at.desc()).all()
    reports = (
        db.query(CitizenReport)
        .filter(CitizenReport.resolved_dma_id == dma_id)
        .order_by(CitizenReport.ts.desc())
        .limit(20)
        .all()
    )
    return {
        **item,
        "cases": [
            {
                "case_id": c.case_id,
                "wo_id": c.wo_id,
                "title": c.title,
                "status": c.status,
                "priority_level": c.priority_level,
                "assigned_crew_id": c.assigned_crew_id,
                "owner_role": c.owner_role,
            }
            for c in cases
        ],
        "recent_reports": [
            {
                "report_id": r.report_id,
                "ts": r.ts.isoformat(),
                "channel": r.channel,
                "text": r.text,
                "language": r.language,
                "duplicate_of": r.duplicate_of or r.inferred_duplicate_of,
                "issue_category": r.issue_category,
            }
            for r in reports
        ],
    }


@router.get("/map")
def get_map_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_data = get_evaluated_queue(db)
    q_by_id = {i["dma_id"]: i for i in q_data["queue"]}
    dmas = db.query(DMA).order_by(DMA.dma_id.asc()).all()
    sites = db.query(CriticalSite).all()
    open_cases = db.query(Case).filter(Case.status != "closed").all()
    case_by_dma = {c.dma_id: c.case_id for c in open_cases}

    features = []
    for d in dmas:
        q = q_by_id.get(d.dma_id, {})
        features.append({
            "dma_id": d.dma_id,
            "name": d.name,
            "zone_code": d.zone_code,
            "centroid_lat": d.centroid_lat,
            "centroid_lon": d.centroid_lon,
            "population_est": d.population_est,
            "pipe_km_est": d.pipe_km_est,
            "boundary_source": d.boundary_source,
            "boundary_geojson": d.boundary_geojson,
            "rank": q.get("rank"),
            "risk_level": q.get("risk_level", "low"),
            "operational_priority": q.get("operational_priority", 0),
            "confidence": q.get("confidence", 0),
            "suspected_issue": q.get("suspected_issue", "normal_operation"),
            "issue_label": q.get("issue_label", "Normal Operation"),
            "degraded_mode": q.get("degraded_mode", False),
            "review_required": q.get("review_required", False),
            "conflict_detected": q.get("conflict_detected", False),
            "data_freshness": q.get("data_freshness", {}),
            "open_work_orders_count": len((q.get("roles", {}).get("hydraulic", {}) or {}).get("open_work_orders", [])),
            "raw_reports_count": (q.get("roles", {}).get("nlp", {}) or {}).get("raw_report_count", 0),
            "independent_reports_count": (q.get("roles", {}).get("nlp", {}) or {}).get("independent_evidence_count", 0),
            "active_case_id": case_by_dma.get(d.dma_id),
            "recommended_next_step": (q.get("explanation") or {}).get("recommended_next_step"),
            "supporting_evidence": (q.get("explanation") or {}).get("supporting_evidence", [])[:3],
            "bangla_alert": (q.get("explanation") or {}).get("bangla_alert"),
        })

    return {
        "replay_clock": q_data["replay_clock"],
        "global_ingest_status": q_data["global_ingest_status"],
        "dmas": features,
        "critical_sites": [
            {
                "site_id": s.site_id,
                "name": s.name,
                "site_type": s.site_type,
                "dma_id": s.dma_id,
                "lat": s.lat,
                "lon": s.lon,
            }
            for s in sites
        ],
    }


# -------------------- Cases, Crews & Field Workflow --------------------
def _serialize_case(c: Case, db: Session) -> dict[str, Any]:
    dma = db.query(DMA).filter(DMA.dma_id == c.dma_id).first()
    crew = db.query(Crew).filter(Crew.crew_id == c.assigned_crew_id).first() if c.assigned_crew_id else None
    wo = db.query(WorkOrder).filter(WorkOrder.wo_id == c.wo_id).first() if c.wo_id else None
    sites = db.query(CriticalSite).filter(CriticalSite.dma_id == c.dma_id).all()
    findings = (
        db.query(FieldFinding)
        .filter(FieldFinding.case_id == c.case_id)
        .order_by(FieldFinding.submitted_at.desc())
        .all()
    )
    audits = (
        db.query(AuditEvent)
        .filter(AuditEvent.entity_type == "case", AuditEvent.entity_id == c.case_id)
        .order_by(AuditEvent.created_at.asc())
        .all()
    )
    return {
        "case_id": c.case_id,
        "dma_id": c.dma_id,
        "dma_name": dma.name if dma else c.dma_id,
        "zone_code": dma.zone_code if dma else "",
        "wo_id": c.wo_id,
        "sla_hours_remaining": wo.sla_hours_remaining if wo else None,
        "title": c.title,
        "suspected_issue": c.suspected_issue,
        "priority_level": c.priority_level,
        "status": c.status,
        "owner_username": c.owner_username,
        "owner_role": c.owner_role,
        "assigned_crew_id": c.assigned_crew_id,
        "assigned_crew_name": crew.crew_name if crew else None,
        "instructions": c.instructions,
        "resolution_code": c.resolution_code,
        "resolution_notes": c.resolution_notes,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "closed_at": c.closed_at.isoformat() if c.closed_at else None,
        "critical_sites": [{"site_id": s.site_id, "name": s.name, "site_type": s.site_type} for s in sites],
        "findings": [
            {
                "id": f.id,
                "crew_id": f.crew_id,
                "submitted_by": f.submitted_by,
                "leak_found": f.leak_found,
                "pressure_issue_observed": f.pressure_issue_observed,
                "visible_water": f.visible_water,
                "additional_inspection_required": f.additional_inspection_required,
                "recommended_status": f.recommended_status,
                "notes": f.notes,
                "attachment_path": f.attachment_path,
                "submitted_at": f.submitted_at.isoformat() if f.submitted_at else None,
            }
            for f in findings
        ],
        "audit_history": [
            {
                "id": a.id,
                "action": a.action,
                "actor_username": a.actor_username,
                "actor_role": a.actor_role,
                "from_state": a.from_state,
                "to_state": a.to_state,
                "details": a.details,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }


@router.get("/cases")
def list_cases(
    status_filter: Optional[str] = Query(None, alias="status"),
    dma_id: Optional[str] = Query(None),
    mine_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Case)
    if current_user.role == "field_crew" and (mine_only or True):
        # Field crew workspace focuses strictly on tasks assigned to their crew
        q = q.filter(Case.assigned_crew_id == current_user.crew_id)
    if status_filter and status_filter != "all":
        q = q.filter(Case.status == status_filter)
    if dma_id:
        q = q.filter(Case.dma_id == dma_id)
    cases = q.order_by(Case.updated_at.desc()).all()
    return {"cases": [_serialize_case(c, db) for c in cases]}


@router.post("/cases", status_code=201)
def api_create_case(
    payload: CreateCaseRequest,
    current_user: User = Depends(require_roles(["coordinator", "admin"])),
    db: Session = Depends(get_db),
):
    q_data = get_evaluated_queue(db)
    dma_ev = next((i for i in q_data["queue"] if i["dma_id"] == payload.dma_id), None)
    case = create_case(
        db=db,
        actor=current_user,
        dma_id=payload.dma_id,
        title=payload.title,
        suspected_issue=payload.suspected_issue,
        priority_level=payload.priority_level,
        instructions=payload.instructions,
        evidence_snapshot={"priority": dma_ev["operational_priority"], "confidence": dma_ev["confidence"]} if dma_ev else None,
    )
    invalidate_queue_cache()
    return _serialize_case(case, db)


@router.post("/cases/{case_id}/assign")
def api_assign_crew(
    case_id: str,
    payload: AssignCrewRequest,
    current_user: User = Depends(require_roles(["coordinator", "admin"])),
    db: Session = Depends(get_db),
):
    case = assign_crew_to_case(
        db=db,
        actor=current_user,
        case_id=case_id,
        crew_id=payload.crew_id,
        instructions=payload.instructions,
        human_approved=payload.human_approved,
    )
    invalidate_queue_cache()
    return _serialize_case(case, db)


@router.post("/cases/{case_id}/transition")
def api_transition_case(
    case_id: str,
    payload: TransitionCaseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = transition_case_status(
        db=db,
        actor=current_user,
        case_id=case_id,
        target_status=payload.target_status,
        notes=payload.notes,
        resolution_code=payload.resolution_code,
    )
    invalidate_queue_cache()
    return _serialize_case(case, db)


@router.post("/cases/{case_id}/findings")
def api_submit_finding(
    case_id: str,
    payload: FieldFindingRequest,
    current_user: User = Depends(require_roles(["field_crew", "coordinator", "admin"])),
    db: Session = Depends(get_db),
):
    finding, case = submit_field_finding(
        db=db,
        actor=current_user,
        case_id=case_id,
        leak_found=payload.leak_found,
        pressure_issue_observed=payload.pressure_issue_observed,
        visible_water=payload.visible_water,
        additional_inspection_required=payload.additional_inspection_required,
        recommended_status=payload.recommended_status,
        notes=payload.notes,
    )
    invalidate_queue_cache()
    return {"finding_id": finding.id, "case": _serialize_case(case, db)}


@router.get("/cases/audit/export.csv")
def export_case_audit_csv(
    case_id: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["coordinator", "nrw_analyst", "admin"])),
    db: Session = Depends(get_db),
):
    """Export case & work-order audit trail as formula-sanitized CSV."""
    q = db.query(AuditEvent).filter(AuditEvent.entity_type.in_(["case", "work_order"]))
    if case_id:
        q = q.filter(AuditEvent.entity_id == case_id)
    events = q.order_by(AuditEvent.created_at.desc()).limit(500).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "entity_type", "entity_id", "action", "actor_username", "actor_role", "from_state", "to_state", "details_json", "created_at"])

    def _csv_safe(val: Any) -> Any:
        s = str(val if val is not None else "")
        return f"'{s}" if s and s[0] in ("=", "+", "-", "@") else s

    for ev in events:
        writer.writerow([
            ev.id,
            ev.entity_type,
            _csv_safe(ev.entity_id),
            _csv_safe(ev.action),
            _csv_safe(ev.actor_username),
            _csv_safe(ev.actor_role),
            _csv_safe(ev.from_state or ""),
            _csv_safe(ev.to_state or ""),
            _csv_safe(json.dumps(ev.details or {}, ensure_ascii=False)),
            ev.created_at.isoformat() if ev.created_at else "",
        ])
    buf.seek(0)
    fname = f"hydrocommand_case_audit_{case_id}.csv" if case_id else "hydrocommand_case_audit_all.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@router.get("/crews")
def list_crews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    crews = db.query(Crew).order_by(Crew.crew_id.asc()).all()
    active_cases = (
        db.query(Case)
        .filter(Case.status.in_(["assigned", "acknowledged", "in_progress"]))
        .all()
    )
    tasks_by_crew: dict[str, list[str]] = {}
    for c in active_cases:
        if c.assigned_crew_id:
            tasks_by_crew.setdefault(c.assigned_crew_id, []).append(c.case_id)
    return {
        "crews": [
            {
                "crew_id": cr.crew_id,
                "crew_name": cr.crew_name,
                "crew_type": cr.crew_type,
                "assignee_role": cr.assignee_role,
                "shift": cr.shift,
                "shift_start": cr.shift_start.isoformat() if cr.shift_start else None,
                "shift_end": cr.shift_end.isoformat() if cr.shift_end else None,
                "status": cr.status,
                "base_zone_code": cr.base_zone_code,
                "max_jobs_per_shift": cr.max_jobs_per_shift,
                "active_tasks": tasks_by_crew.get(cr.crew_id, []),
                "remaining_capacity": max(0, cr.max_jobs_per_shift - len(tasks_by_crew.get(cr.crew_id, [])))
                if cr.status == "available"
                else 0,
            }
            for cr in crews
        ]
    }


# -------------------- Analyst: Analytics, Reports & Intelligence --------------------
@router.get("/analytics/timeseries")
def get_analytics_timeseries(
    dma_id: str = Query("DMA-GUL-014"),
    days: int = Query(35, ge=7, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_data = get_evaluated_queue(db)
    dmas = db.query(DMA).order_by(DMA.dma_id.asc()).all()
    metrics = (
        db.query(
            DMAMetric.ts,
            DMAMetric.metered_consumption_kl,
            DMAMetric.night_flow_kl_h,
            DMAMetric.inflow_kl,
            DMAMetric.data_quality_flags,
            DMAMetric.source_provenance,
        )
        .filter(DMAMetric.dma_id == dma_id)
        .order_by(DMAMetric.ts.asc())
        .all()
    )
    tail = metrics[-days:]
    series = []
    for m in tail:
        al = round(m.inflow_kl - m.metered_consumption_kl, 2)
        al_pct = round((al / max(1.0, m.inflow_kl)) * 100.0, 2)
        series.append({
            "ts": m.ts.isoformat(),
            "date": m.ts.strftime("%Y-%m-%d"),
            "inflow_kl": round(m.inflow_kl, 2),
            "metered_consumption_kl": round(m.metered_consumption_kl, 2),
            "night_flow_kl_h": round(m.night_flow_kl_h, 2),
            "apparent_loss_kl": al,
            "apparent_loss_pct": al_pct,
            "flags": m.data_quality_flags or ["ok"],
            "is_synthetic": m.source_provenance == "synthetic_baseline_extension",
            "source_provenance": m.source_provenance,
        })

    comparison = []
    for item in q_data["queue"]:
        lm = item.get("latest_metrics") or {}
        inflow = lm.get("inflow_kl", 1.0) or 1.0
        al = lm.get("apparent_loss_kl", 0.0)
        comparison.append({
            "dma_id": item["dma_id"],
            "dma_name": item["dma_name"],
            "apparent_loss_kl": al,
            "apparent_loss_pct": round((al / inflow) * 100.0, 1),
            "night_flow_kl_h": lm.get("night_flow_kl_h", 0.0),
            "night_flow_pct_change": item["roles"]["temporal"].get("night_flow_pct_change", 0.0),
            "suspected_issue": item["suspected_issue"],
            "issue_label": item["issue_label"],
            "risk_level": item["risk_level"],
            "confidence": item["confidence"],
        })

    return {
        "selected_dma_id": dma_id,
        "available_dmas": [{"dma_id": d.dma_id, "name": d.name} for d in dmas],
        "series": series,
        "dma_comparison": comparison,
        "summary": {
            "avg_apparent_loss_pct": round(
                sum(max(0.0, c["apparent_loss_pct"]) for c in comparison) / max(1, len(comparison)), 1
            ),
            "highest_risk_dma": comparison[0]["dma_id"] if comparison else None,
            "night_flow_alerts": sum(1 for c in comparison if (c["night_flow_pct_change"] or 0) >= 10.0),
            "possible_billing_artifacts": sum(1 for c in comparison if c["suspected_issue"] == "billing_batch_artifact"),
        },
    }


@router.get("/reports")
def get_citizen_reports_intelligence(
    dma_id: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Ensure NLP clusters are up-to-date
    get_evaluated_queue(db)
    rq = db.query(CitizenReport).order_by(CitizenReport.ts.desc())
    if dma_id and dma_id != "all":
        rq = rq.filter(CitizenReport.resolved_dma_id == dma_id)
    if language and language != "all":
        rq = rq.filter(CitizenReport.language == language)
    reports = rq.all()
    clusters = db.query(ComplaintCluster).order_by(ComplaintCluster.raw_report_count.desc()).all()
    dmas = {d.dma_id: d.name for d in db.query(DMA).all()}

    from app.intelligence.nlp import detect_language

    total_raw = len(reports)
    dups = sum(1 for r in reports if r.duplicate_of or r.inferred_duplicate_of)
    ambig = sum(1 for r in reports if r.location_ambiguous or r.resolved_dma_id is None)
    serialized_reports = []
    mislabeled_count = 0
    for r in reports:
        det_lang = detect_language(r.text)
        reported_lang = (r.language or "").lower()
        lang_mislabeled = (
            (det_lang == "banglish" and reported_lang == "en")
            or (det_lang == "bn" and reported_lang == "en")
            or (det_lang == "en" and reported_lang == "bn")
        )
        if lang_mislabeled:
            mislabeled_count += 1
        serialized_reports.append({
            "report_id": r.report_id,
            "ts": r.ts.isoformat() if r.ts else None,
            "channel": r.channel,
            "text": r.text,
            "language": r.language,
            "detected_language": det_lang,
            "language_mislabeled": lang_mislabeled,
            "landmark": r.landmark,
            "dma_id_hint": r.dma_id_hint,
            "resolved_dma_id": r.resolved_dma_id,
            "resolved_dma_name": dmas.get(r.resolved_dma_id) if r.resolved_dma_id else None,
            "location_confidence": r.location_confidence,
            "location_ambiguous": r.location_ambiguous,
            "location_override_by": r.location_override_by,
            "duplicate_of": r.duplicate_of,
            "inferred_duplicate_of": r.inferred_duplicate_of,
            "cluster_id": r.cluster_id,
            "issue_category": r.issue_category,
            "severity_est": r.severity_est,
            "source_provenance": r.source_provenance,
        })
    return {
        "summary": {
            "total_reports": total_raw,
            "duplicates_identified": dups,
            "unique_reports": max(0, total_raw - dups),
            "high_severity_clusters": sum(1 for c in clusters if c.severity_est == "high"),
            "ambiguous_location_reports": ambig,
            "mislabeled_language_reports": mislabeled_count,
        },
        "clusters": [
            {
                "cluster_id": c.cluster_id,
                "dma_id": c.dma_id,
                "dma_name": dmas.get(c.dma_id, "Uncertain Location"),
                "issue_category": c.issue_category,
                "raw_report_count": c.raw_report_count,
                "independent_evidence_count": c.independent_evidence_count,
                "duplicate_count": c.duplicate_count,
                "severity_est": c.severity_est,
                "mapping_reliability": c.mapping_reliability,
                "is_ambiguous": c.is_ambiguous,
                "representative_text": c.representative_text,
                "first_ts": c.first_ts.isoformat() if c.first_ts else None,
                "last_ts": c.last_ts.isoformat() if c.last_ts else None,
            }
            for c in clusters
        ],
        "reports": serialized_reports,
        "dmas": [{"dma_id": k, "name": v} for k, v in sorted(dmas.items())],
    }


@router.patch("/reports/{report_id}/location")
def override_report_location(
    report_id: str,
    payload: LocationOverrideRequest,
    current_user: User = Depends(require_roles(["nrw_analyst", "coordinator", "admin"])),
    db: Session = Depends(get_db),
):
    if get_system_state(db, "read_only_mode", False):
        raise HTTPException(status_code=503, detail="Platform is in read-only degraded mode.")
    rep = db.query(CitizenReport).filter(CitizenReport.report_id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    if payload.dma_id:
        dma = db.query(DMA).filter(DMA.dma_id == payload.dma_id).first()
        if not dma:
            raise HTTPException(status_code=400, detail=f"Unknown DMA '{payload.dma_id}'.")
    prev_dma = rep.resolved_dma_id
    rep.resolved_dma_id = payload.dma_id
    rep.location_ambiguous = payload.dma_id is None
    rep.location_confidence = 0.98 if payload.dma_id else 0.15
    rep.location_override_by = current_user.username

    db.add(
        AuditEvent(
            entity_type="report",
            entity_id=report_id,
            action="location_mapping_corrected",
            actor_username=current_user.username,
            actor_role=current_user.role,
            from_state=prev_dma or "ambiguous",
            to_state=payload.dma_id or "ambiguous",
            details={"reason": payload.reason},
        )
    )
    db.commit()
    from app.ingestion.validator import parse_iso_utc
    clock = parse_iso_utc(get_system_state(db, "replay_clock", get_settings().default_replay_clock))
    fusion_engine.nlp.process_all_reports(db, clock, persist=True)
    invalidate_queue_cache()
    return {"report_id": report_id, "resolved_dma_id": rep.resolved_dma_id, "override_by": current_user.username}


@router.get("/intelligence/evaluation")
def get_model_evaluation_report(current_user: User = Depends(get_current_user)):
    settings = get_settings()
    eval_path = settings.reports_dir / "model_evaluation.json"
    eval_data = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else {}
    manifest_path = settings.external_data_dir / "source_manifest.json"
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    return {
        "model_evaluation": eval_data,
        "external_sources_summary": {
            "total_candidates": manifest_data.get("total_candidates", 0),
            "downloaded_sources": manifest_data.get("downloaded_sources", 0),
            "downloaded_list": [
                {"id": s["id"], "name": s["name"], "license": s["license"], "purpose": s["intended_purpose"]}
                for s in manifest_data.get("sources", [])
                if s.get("download_status") == "downloaded"
            ],
        },
    }


# -------------------- Admin: Health, Ingestion & Scenario Replay --------------------
@router.get("/admin/health")
def get_admin_health(
    current_user: User = Depends(require_roles(["admin", "coordinator", "nrw_analyst"])),
    db: Session = Depends(get_db),
):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    disabled_roles = list(get_system_state(db, "disabled_roles", []) or [])
    read_only = bool(get_system_state(db, "read_only_mode", False))
    global_ingest = get_system_state(db, "global_ingest_status", "ok")
    replay_clock = get_system_state(db, "replay_clock", get_settings().default_replay_clock)
    sensors = db.query(SensorFeed).order_by(SensorFeed.dma_id.asc()).all()
    rejected_total = db.query(RejectedRecord).count()
    replays_total = db.query(ScenarioReplay).count()

    overall = "healthy"
    if not db_ok or read_only or disabled_roles or global_ingest != "ok" or any(s.feed_status != "live" for s in sensors):
        overall = "degraded"

    return {
        "overall_status": overall,
        "database_connected": db_ok,
        "read_only_mode": read_only,
        "global_ingest_status": global_ingest,
        "replay_clock": replay_clock,
        "models": fusion_engine.model_health(disabled_roles),
        "runtime_metrics": telemetry.summary(),
        "counters": {
            "rejected_records_total": rejected_total,
            "scenario_replays_total": replays_total,
        },
        "sensors": [
            {
                "sensor_id": s.sensor_id,
                "dma_id": s.dma_id,
                "feed_status": s.feed_status,
                "last_live_at": s.last_live_at.isoformat() if s.last_live_at else None,
                "status_updated_at": s.status_updated_at.isoformat() if s.status_updated_at else None,
            }
            for s in sensors
        ],
    }


@router.post("/admin/resilience/toggle")
def toggle_resilience_controls(
    payload: ResilienceToggleRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    valid_roles = {"temporal", "hydraulic", "nlp", "impact"}
    if payload.disabled_roles is not None:
        cleaned = sorted({r for r in payload.disabled_roles if r in valid_roles})
        set_system_state(db, "disabled_roles", cleaned)
        telemetry.log_event("warning", f"Admin updated simulated unavailable roles: {cleaned or 'none (all healthy)'}")
        db.add(
            AuditEvent(
                entity_type="system",
                entity_id="resilience",
                action="toggle_disabled_roles",
                actor_username=current_user.username,
                actor_role=current_user.role,
                from_state=None,
                to_state=",".join(cleaned) or "all_healthy",
                details={"disabled_roles": cleaned},
            )
        )
    if payload.read_only_mode is not None:
        set_system_state(db, "read_only_mode", bool(payload.read_only_mode))
        telemetry.log_event("warning", f"Admin toggled safe read_only_mode={payload.read_only_mode}")
    db.commit()
    invalidate_queue_cache()
    q = get_evaluated_queue(db, force_refresh=True)
    return {
        "disabled_roles": get_system_state(db, "disabled_roles", []),
        "read_only_mode": get_system_state(db, "read_only_mode", False),
        "any_degraded": q["any_degraded"],
    }


@router.get("/admin/ingestion")
def get_ingestion_overview(
    current_user: User = Depends(require_roles(["admin", "nrw_analyst", "coordinator"])),
    db: Session = Depends(get_db),
):
    runs = db.query(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(40).all()
    rejections = db.query(RejectedRecord).order_by(RejectedRecord.created_at.desc()).limit(50).all()

    # Provenance counts across dma_metrics
    official_metrics = db.query(DMAMetric).filter(DMAMetric.source_provenance == "official_sample").count()
    synth_metrics = db.query(DMAMetric).filter(DMAMetric.source_provenance == "synthetic_baseline_extension").count()
    scenario_metrics = (
        db.query(DMAMetric)
        .filter(~DMAMetric.source_provenance.in_(["official_sample", "synthetic_baseline_extension"]))
        .count()
    )

    manifest_path = get_settings().external_data_dir / "source_manifest.json"
    ext_manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"sources": []}

    return {
        "provenance_counts": {
            "official_sample_metrics": official_metrics,
            "synthetic_baseline_metrics": synth_metrics,
            "scenario_or_live_metrics": scenario_metrics,
            "total_reports": db.query(CitizenReport).count(),
            "total_work_orders": db.query(WorkOrder).count(),
        },
        "runs": [
            {
                "run_id": r.run_id,
                "source_name": r.source_name,
                "entity_type": r.entity_type,
                "source_provenance": r.source_provenance,
                "total_rows": r.total_rows,
                "accepted_rows": r.accepted_rows,
                "rejected_rows": r.rejected_rows,
                "status": r.status,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "triggered_by": r.triggered_by,
            }
            for r in runs
        ],
        "rejected_records": [
            {
                "id": rej.id,
                "run_id": rej.run_id,
                "entity_type": rej.entity_type,
                "row_number": rej.row_number,
                "raw_payload": rej.raw_payload,
                "error_reason": rej.error_reason,
                "created_at": rej.created_at.isoformat() if rej.created_at else None,
            }
            for rej in rejections
        ],
        "external_manifest": ext_manifest,
    }


@router.post("/admin/ingestion/run-invalid-sample")
def run_invalid_ingest_sample(
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if get_system_state(db, "read_only_mode", False):
        raise HTTPException(status_code=503, detail="Platform is in read-only degraded mode.")
    inv_path = get_settings().official_data_dir / "samples" / "invalid_ingest.csv"
    res = ingest_csv_file(
        db=db,
        entity_type="dma_metrics",
        file_path=inv_path,
        source_provenance="official_invalid_ingest_test",
        triggered_by=current_user.username,
    )
    if res["rejected_rows"] > 0:
        INGEST_REJECTED_TOTAL.inc(res["rejected_rows"])
        telemetry.log_event("warning", f"Rejected {res['rejected_rows']}/{res['total_rows']} invalid rows from invalid_ingest.csv")
    return res


@router.post("/admin/ingestion/upload")
async def upload_csv_ingest(
    entity_type: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if get_system_state(db, "read_only_mode", False):
        raise HTTPException(status_code=503, detail="Platform is in read-only degraded mode.")
    json_entities = ("pressure_feed_status", "work_order_update")
    csv_entities = ("dma_metrics", "citizen_reports", "work_orders", "pressure_events")
    if entity_type not in csv_entities + json_entities:
        raise HTTPException(status_code=400, detail=f"Unsupported upload entity_type '{entity_type}'.")
    safe_name = Path(file.filename or f"upload_{entity_type}.csv").name
    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Upload exceeds 5 MB limit.")

    if entity_type in json_entities:
        if not safe_name.lower().endswith(".json"):
            raise HTTPException(status_code=400, detail=f"Entity '{entity_type}' requires a .json file.")
        from app.ingestion.validator import OfficialSchemaValidator, parse_iso_utc
        import uuid

        try:
            payload = json.loads(raw_bytes.decode("utf-8-sig"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON syntax: {exc}")

        validator = OfficialSchemaValidator()
        verr = validator.validate_record(entity_type, payload)
        run_id = f"ING-{uuid.uuid4().hex[:10].upper()}"
        if verr:
            db.add(
                IngestionRun(
                    run_id=run_id,
                    entity_type=entity_type,
                    source_name=safe_name,
                    source_provenance="admin_upload",
                    triggered_by=current_user.username,
                    status="rejected",
                    total_rows=1,
                    accepted_rows=0,
                    rejected_rows=1,
                )
            )
            db.add(
                RejectedRecord(
                    run_id=run_id,
                    entity_type=entity_type,
                    row_number=1,
                    error_reason=verr,
                    raw_payload={"source": safe_name},
                )
            )
            db.commit()
            INGEST_REJECTED_TOTAL.inc(1)
            return {
                "run_id": run_id,
                "entity_type": entity_type,
                "source_name": safe_name,
                "status": "rejected",
                "total_rows": 1,
                "accepted_rows": 0,
                "rejected_rows": 1,
                "error": verr,
            }

        if entity_type == "pressure_feed_status":
            set_system_state(db, "global_ingest_status", payload["global_ingest_status"])
            overlay_dt = datetime.now(timezone.utc)
            for s in payload["sensors"]:
                sf = db.query(SensorFeed).filter(SensorFeed.sensor_id == s["sensor_id"]).first()
                last_live = parse_iso_utc(s["last_live_at"])
                if sf:
                    sf.feed_status = s["feed_status"]
                    sf.last_live_at = last_live
                    sf.status_updated_at = overlay_dt
                    sf.source_provenance = "admin_upload"
                else:
                    db.add(
                        SensorFeed(
                            sensor_id=s["sensor_id"],
                            dma_id=s["dma_id"],
                            feed_status=s["feed_status"],
                            last_live_at=last_live,
                            status_updated_at=overlay_dt,
                            source_provenance="admin_upload",
                        )
                    )
            for ov in payload.get("dma_metric_overlay", []):
                latest_metric = (
                    db.query(DMAMetric)
                    .filter(DMAMetric.dma_id == ov["dma_id"])
                    .order_by(DMAMetric.ts.desc())
                    .first()
                )
                if latest_metric:
                    merged_flags = sorted(set((latest_metric.data_quality_flags or []) + ov["data_quality_flags"]))
                    if "stale" in merged_flags and "ok" in merged_flags:
                        merged_flags.remove("ok")
                    latest_metric.data_quality_flags = merged_flags
                    latest_metric.flags_updated_at = parse_iso_utc(ov["ts"])
        else:
            wo = db.query(WorkOrder).filter(WorkOrder.wo_id == payload["wo_id"]).first()
            if not wo:
                raise HTTPException(status_code=404, detail=f"Work order '{payload['wo_id']}' not found.")
            prev_status = wo.status
            preserved_owner = wo.assignee_role
            closed_dt = parse_iso_utc(payload["closed_at"]) if payload.get("closed_at") else datetime.now(timezone.utc)
            wo.status = payload["status"]
            wo.closed_at = closed_dt
            wo.resolution_code = payload.get("resolution_code")
            wo.notes = payload.get("notes")
            wo.assignee_role = preserved_owner
            linked_case = db.query(Case).filter(Case.wo_id == wo.wo_id).first()
            if linked_case:
                prev_c = linked_case.status
                linked_case.status = "closed" if payload["status"] == "closed" else linked_case.status
                linked_case.closed_at = closed_dt if payload["status"] == "closed" else linked_case.closed_at
                linked_case.resolution_code = payload.get("resolution_code")
                linked_case.resolution_notes = payload.get("notes")
                db.add(
                    AuditEvent(
                        entity_type="case",
                        entity_id=linked_case.case_id,
                        action="work_order_json_upload_merged",
                        actor_username=current_user.username,
                        actor_role=current_user.role,
                        from_state=prev_c,
                        to_state=linked_case.status,
                        details={
                            "wo_id": wo.wo_id,
                            "preserved_assignee_role": preserved_owner,
                            "resolution_code": wo.resolution_code,
                            "notes": wo.notes,
                        },
                    )
                )
            db.add(
                AuditEvent(
                    entity_type="work_order",
                    entity_id=wo.wo_id,
                    action="work_order_json_upload_merged",
                    actor_username=current_user.username,
                    actor_role=current_user.role,
                    from_state=prev_status,
                    to_state=wo.status,
                    details={"preserved_assignee_role": preserved_owner, "resolution_code": wo.resolution_code},
                )
            )

        db.add(
            IngestionRun(
                run_id=run_id,
                entity_type=entity_type,
                source_name=safe_name,
                source_provenance="admin_upload",
                triggered_by=current_user.username,
                status="completed",
                total_rows=1,
                accepted_rows=1,
                rejected_rows=0,
            )
        )
        db.commit()
        invalidate_queue_cache()
        return {
            "run_id": run_id,
            "entity_type": entity_type,
            "source_name": safe_name,
            "status": "completed",
            "total_rows": 1,
            "accepted_rows": 1,
            "rejected_rows": 0,
        }

    if not safe_name.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are permitted for tabular ingestion upload.")
    res = ingest_csv_text(
        db=db,
        entity_type=entity_type,
        csv_text=raw_bytes.decode("utf-8-sig", errors="replace"),
        source_name=safe_name,
        source_provenance="admin_upload",
        triggered_by=current_user.username,
    )
    if res["rejected_rows"] > 0:
        INGEST_REJECTED_TOTAL.inc(res["rejected_rows"])
    if res["accepted_rows"] > 0:
        invalidate_queue_cache()
    return res


@router.get("/admin/ingestion/rejected.csv")
def download_rejected_csv(
    current_user: User = Depends(require_roles(["admin", "nrw_analyst"])),
    db: Session = Depends(get_db),
):
    rows = db.query(RejectedRecord).order_by(RejectedRecord.created_at.desc()).limit(200).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "run_id", "entity_type", "row_number", "error_reason", "sanitized_payload", "created_at"])
    def _csv_safe(val: Any) -> Any:
        s = str(val)
        return f"'{s}" if s and s[0] in ("=", "+", "-", "@") else s

    for r in rows:
        writer.writerow([
            r.id,
            r.run_id,
            r.entity_type,
            r.row_number,
            _csv_safe(r.error_reason),
            _csv_safe(json.dumps(r.raw_payload, ensure_ascii=False)),
            r.created_at.isoformat() if r.created_at else "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=hydrocommand_rejected_records.csv"},
    )


@router.get("/admin/scenarios")
def get_scenarios_overview(
    current_user: User = Depends(require_roles(["admin", "coordinator", "nrw_analyst"])),
    db: Session = Depends(get_db),
):
    history = db.query(ScenarioReplay).order_by(ScenarioReplay.created_at.desc()).limit(25).all()
    audits = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(40).all()

    load_test_path = get_settings().reports_dir / "load_test_results.json"
    load_test = json.loads(load_test_path.read_text(encoding="utf-8")) if load_test_path.exists() else None

    return {
        "active_scenarios": get_system_state(db, "active_scenarios", []),
        "replay_clock": get_system_state(db, "replay_clock", get_settings().default_replay_clock),
        "global_ingest_status": get_system_state(db, "global_ingest_status", "ok"),
        "disabled_roles": get_system_state(db, "disabled_roles", []),
        "history": [
            {
                "replay_id": h.replay_id,
                "scenario_code": h.scenario_code,
                "applied_by": h.applied_by,
                "replay_clock": h.replay_clock.isoformat() if h.replay_clock else None,
                "affected_dmas": h.affected_dmas,
                "before_summary": h.before_summary,
                "after_summary": h.after_summary,
                "audit_summary": h.audit_summary,
                "duration_ms": h.duration_ms,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history
        ],
        "audit_events": [
            {
                "id": a.id,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "action": a.action,
                "actor_username": a.actor_username,
                "actor_role": a.actor_role,
                "from_state": a.from_state,
                "to_state": a.to_state,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
        "load_test_results": load_test,
    }


@router.post("/admin/scenarios/reset")
def api_reset_baseline(
    current_user: User = Depends(require_roles(["admin", "coordinator"])),
    db: Session = Depends(get_db),
):
    res = reset_to_baseline(db, fusion_engine, actor_username=current_user.username, actor_role=current_user.role)
    SCENARIO_REPLAYS_TOTAL.labels("RESET").inc()
    invalidate_queue_cache()
    log_json("INFO", "scenario_reset", actor=current_user.username, replay_id=res["replay_id"])
    return res


@router.post("/admin/scenarios/replay/{scenario_code}")
def api_replay_scenario(
    scenario_code: str,
    payload: Optional[ReplayRequest] = None,
    current_user: User = Depends(require_roles(["admin", "coordinator"])),
    db: Session = Depends(get_db),
):
    if get_system_state(db, "read_only_mode", False):
        raise HTTPException(status_code=503, detail="Platform is in read-only degraded mode.")
    reset_first = payload.reset_first if payload else False
    res = apply_scenario(
        db=db,
        fusion=fusion_engine,
        scenario_code=scenario_code,
        actor_username=current_user.username,
        actor_role=current_user.role,
        reset_first=reset_first,
    )
    SCENARIO_REPLAYS_TOTAL.labels(res["scenario_code"]).inc()
    invalidate_queue_cache()
    log_json(
        "INFO",
        "scenario_replayed",
        scenario=res["scenario_code"],
        actor=current_user.username,
        affected=res["affected_dmas"],
    )
    return res
