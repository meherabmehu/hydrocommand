from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.db.models import (
    AuditEvent,
    Case,
    Crew,
    DMA,
    FieldFinding,
    User,
    WorkOrder,
)
from app.ingestion.loader import get_system_state

VALID_TRANSITIONS: dict[str, set[str]] = {
    "detected": {"reviewed", "assigned", "escalated", "closed"},
    "reviewed": {"assigned", "escalated", "closed"},
    "assigned": {"acknowledged", "in_progress", "assigned", "escalated", "resolved", "closed"},
    "acknowledged": {"in_progress", "escalated", "resolved"},
    "in_progress": {"resolved", "escalated", "assigned"},
    "escalated": {"assigned", "in_progress", "resolved", "closed"},
    "resolved": {"closed", "escalated", "in_progress"},
    "closed": {"reviewed"},
}


def _check_writable(db: Session) -> None:
    if get_system_state(db, "read_only_mode", False):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Platform is currently in safe read-only degraded mode. Case mutations cannot be saved until database writes recover.",
        )


def create_case(
    db: Session,
    actor: User,
    dma_id: str,
    title: str,
    suspected_issue: str,
    priority_level: str = "medium",
    instructions: Optional[str] = None,
    evidence_snapshot: Optional[dict[str, Any]] = None,
) -> Case:
    _check_writable(db)
    if actor.role not in ("coordinator", "admin"):
        raise HTTPException(status_code=403, detail="Only coordinators or admins can open new operational cases.")
    dma = db.query(DMA).filter(DMA.dma_id == dma_id).first()
    if not dma:
        raise HTTPException(status_code=404, detail=f"DMA '{dma_id}' not found.")

    case_id = f"CASE-{dma.zone_code}-{uuid.uuid4().hex[:6].upper()}"
    now = datetime.now(timezone.utc)
    case = Case(
        case_id=case_id,
        dma_id=dma_id,
        title=title,
        suspected_issue=suspected_issue,
        priority_level=priority_level if priority_level in ("high", "medium", "low") else "medium",
        status="detected",
        owner_username=actor.username,
        owner_role=actor.role,
        instructions=instructions or f"Verify suspected water loss in {dma.name} ({dma_id}) before any excavation.",
        evidence_snapshot=evidence_snapshot,
        created_at=now,
        updated_at=now,
    )
    db.add(case)
    db.add(
        AuditEvent(
            entity_type="case",
            entity_id=case_id,
            action="case_created",
            actor_username=actor.username,
            actor_role=actor.role,
            from_state=None,
            to_state="detected",
            details={"dma_id": dma_id, "priority_level": case.priority_level, "suspected_issue": suspected_issue},
        )
    )
    db.commit()
    db.refresh(case)
    return case


def assign_crew_to_case(
    db: Session,
    actor: User,
    case_id: str,
    crew_id: str,
    instructions: Optional[str] = None,
    human_approved: bool = True,
) -> Case:
    _check_writable(db)
    if actor.role not in ("coordinator", "admin"):
        raise HTTPException(status_code=403, detail="Only coordinators or admins can assign field crews.")
    if not human_approved:
        raise HTTPException(
            status_code=400,
            detail="Explicit human coordinator approval is required before assigning a field crew.",
        )

    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    if case.status == "closed":
        raise HTTPException(status_code=400, detail="Cannot assign a crew to a closed case. Reopen it first.")

    crew = db.query(Crew).filter(Crew.crew_id == crew_id).first()
    if not crew:
        raise HTTPException(status_code=404, detail=f"Crew '{crew_id}' not found.")
    if crew.status != "available":
        raise HTTPException(
            status_code=400,
            detail=f"Crew '{crew.crew_name}' ({crew.crew_id}) is currently '{crew.status}' and cannot be assigned.",
        )

    # Prevent exceeding crew shift capacity and duplicate simultaneous task on same case
    active_count = (
        db.query(Case)
        .filter(
            Case.assigned_crew_id == crew_id,
            Case.case_id != case_id,
            Case.status.in_(["assigned", "acknowledged", "in_progress"]),
        )
        .count()
    )
    if active_count >= crew.max_jobs_per_shift:
        raise HTTPException(
            status_code=400,
            detail=f"Crew '{crew.crew_name}' has reached max capacity ({active_count}/{crew.max_jobs_per_shift} active tasks this shift).",
        )

    prev_status = case.status
    prev_crew = case.assigned_crew_id
    case.assigned_crew_id = crew_id
    case.status = "assigned"
    case.owner_username = actor.username
    case.owner_role = crew.assignee_role or actor.role
    if instructions:
        case.instructions = instructions
    case.updated_at = datetime.now(timezone.utc)

    # Sync linked WorkOrder transactionally
    if case.wo_id:
        wo = db.query(WorkOrder).filter(WorkOrder.wo_id == case.wo_id).first()
        if wo:
            wo.status = "assigned"
            wo.assignee_role = crew.assignee_role or wo.assignee_role

    db.add(
        AuditEvent(
            entity_type="case",
            entity_id=case.case_id,
            action="crew_assigned" if not prev_crew else "crew_reassigned",
            actor_username=actor.username,
            actor_role=actor.role,
            from_state=prev_status,
            to_state="assigned",
            details={
                "crew_id": crew_id,
                "crew_name": crew.crew_name,
                "previous_crew_id": prev_crew,
                "human_approved": True,
                "instructions": case.instructions,
            },
        )
    )
    db.commit()
    db.refresh(case)
    return case


def transition_case_status(
    db: Session,
    actor: User,
    case_id: str,
    target_status: str,
    notes: Optional[str] = None,
    resolution_code: Optional[str] = None,
) -> Case:
    _check_writable(db)
    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")

    # Role permission enforcement
    if actor.role == "nrw_analyst":
        raise HTTPException(status_code=403, detail="NRW Analysts have read-only access to operational case transitions.")

    if actor.role == "field_crew":
        if not actor.crew_id or case.assigned_crew_id != actor.crew_id:
            raise HTTPException(
                status_code=403,
                detail="Field crew members can only update cases assigned to their own crew.",
            )
        if target_status not in ("acknowledged", "in_progress", "resolved", "escalated"):
            raise HTTPException(
                status_code=403,
                detail=f"Field crew cannot transition a case to '{target_status}'. Final closure requires coordinator review.",
            )

    allowed = VALID_TRANSITIONS.get(case.status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid transition from '{case.status}' to '{target_status}'. Allowed: {sorted(allowed)}.",
        )

    prev_status = case.status
    now = datetime.now(timezone.utc)
    case.status = target_status
    case.updated_at = now
    if resolution_code:
        case.resolution_code = resolution_code
    if notes:
        case.resolution_notes = notes
    if target_status == "closed":
        case.closed_at = now

    if case.wo_id:
        wo = db.query(WorkOrder).filter(WorkOrder.wo_id == case.wo_id).first()
        if wo:
            wo_map = {
                "reviewed": "open",
                "assigned": "assigned",
                "acknowledged": "assigned",
                "in_progress": "in_progress",
                "escalated": "escalated",
                "resolved": "in_progress",
                "closed": "closed",
            }
            wo.status = wo_map.get(target_status, wo.status)
            if target_status == "closed":
                wo.closed_at = now
                if resolution_code:
                    wo.resolution_code = resolution_code
                if notes:
                    wo.notes = notes

    db.add(
        AuditEvent(
            entity_type="case",
            entity_id=case.case_id,
            action="status_transition",
            actor_username=actor.username,
            actor_role=actor.role,
            from_state=prev_status,
            to_state=target_status,
            details={"notes": notes, "resolution_code": resolution_code},
        )
    )
    db.commit()
    db.refresh(case)
    return case


def submit_field_finding(
    db: Session,
    actor: User,
    case_id: str,
    leak_found: str,
    pressure_issue_observed: bool,
    visible_water: bool,
    additional_inspection_required: bool,
    recommended_status: str,
    notes: Optional[str] = None,
    attachment_path: Optional[str] = None,
) -> tuple[FieldFinding, Case]:
    _check_writable(db)
    if actor.role not in ("field_crew", "coordinator", "admin"):
        raise HTTPException(status_code=403, detail="Unauthorized to submit field investigation findings.")

    case = db.query(Case).filter(Case.case_id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")

    if actor.role == "field_crew":
        if not actor.crew_id or case.assigned_crew_id != actor.crew_id:
            raise HTTPException(
                status_code=403,
                detail="Field crew members can only submit findings for cases assigned to their own crew.",
            )

    crew_id = case.assigned_crew_id or actor.crew_id
    if not crew_id:
        raise HTTPException(status_code=400, detail="Case has no assigned crew; assign a crew before recording field findings.")

    if leak_found not in ("yes", "no", "uncertain"):
        raise HTTPException(status_code=400, detail="leak_found must be one of: yes, no, uncertain.")
    if recommended_status not in ("repair_needed", "further_investigation", "escalate", "completed"):
        raise HTTPException(
            status_code=400,
            detail="recommended_status must be one of: repair_needed, further_investigation, escalate, completed.",
        )

    now = datetime.now(timezone.utc)
    finding = FieldFinding(
        case_id=case.case_id,
        crew_id=crew_id,
        submitted_by=actor.username,
        leak_found=leak_found,
        pressure_issue_observed=pressure_issue_observed,
        visible_water=visible_water,
        additional_inspection_required=additional_inspection_required,
        recommended_status=recommended_status,
        notes=notes,
        attachment_path=attachment_path,
        submitted_at=now,
    )
    db.add(finding)

    prev_status = case.status
    status_next = {
        "repair_needed": "escalated",
        "escalate": "escalated",
        "further_investigation": "in_progress",
        "completed": "resolved",
    }[recommended_status]
    case.status = status_next
    case.resolution_notes = notes or case.resolution_notes
    case.updated_at = now

    if case.wo_id:
        wo = db.query(WorkOrder).filter(WorkOrder.wo_id == case.wo_id).first()
        if wo:
            wo.status = "escalated" if status_next == "escalated" else "in_progress"
            if notes:
                wo.notes = notes

    db.add(
        AuditEvent(
            entity_type="case",
            entity_id=case.case_id,
            action="field_finding_submitted",
            actor_username=actor.username,
            actor_role=actor.role,
            from_state=prev_status,
            to_state=status_next,
            details={
                "crew_id": crew_id,
                "leak_found": leak_found,
                "pressure_issue_observed": pressure_issue_observed,
                "visible_water": visible_water,
                "recommended_status": recommended_status,
                "notes": notes,
            },
        )
    )
    db.commit()
    db.refresh(finding)
    db.refresh(case)
    return finding, case
