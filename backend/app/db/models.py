from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.db.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(128), unique=True, nullable=False)
    full_name = Column(String(128), nullable=False)
    role = Column(String(32), nullable=False, index=True)  # coordinator, field_crew, nrw_analyst, admin
    password_hash = Column(String(256), nullable=False)
    crew_id = Column(String(32), ForeignKey("crews.crew_id"), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DMA(Base):
    __tablename__ = "dmas"

    dma_id = Column(String(32), primary_key=True)
    name = Column(String(128), nullable=False)
    zone_code = Column(String(16), nullable=False, index=True)
    centroid_lat = Column(Float, nullable=False)
    centroid_lon = Column(Float, nullable=False)
    population_est = Column(Integer, default=0)
    pipe_km_est = Column(Float, default=0.0)
    parent_dma_id = Column(String(32), nullable=True)
    boundary_geojson = Column(JSON, nullable=True)
    boundary_source = Column(String(32), default="centroid_only", nullable=False)
    source_provenance = Column(String(64), default="official_sample", nullable=False)

    metrics = relationship("DMAMetric", back_populates="dma", cascade="all, delete-orphan")
    critical_sites = relationship("CriticalSite", back_populates="dma", cascade="all, delete-orphan")


class DMAMetric(Base):
    __tablename__ = "dma_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    ts = Column(DateTime(timezone=True), nullable=False, index=True)
    metered_consumption_kl = Column(Float, nullable=False)
    night_flow_kl_h = Column(Float, nullable=False)
    inflow_kl = Column(Float, nullable=False)
    data_quality_flags = Column(JSON, nullable=False, default=list)
    flags_updated_at = Column(DateTime(timezone=True), nullable=True)
    ground_truth_tag = Column(String(64), nullable=True)  # Validation ONLY; never read by inference
    source_provenance = Column(String(64), nullable=False, default="official_sample", index=True)
    generator_version = Column(String(32), nullable=True)
    generator_seed = Column(Integer, nullable=True)

    dma = relationship("DMA", back_populates="metrics")

    __table_args__ = (
        UniqueConstraint("dma_id", "ts", "source_provenance", name="uq_dma_metric_ts_src"),
        Index("ix_dma_metric_dma_ts", "dma_id", "ts"),
    )


class PressureEvent(Base):
    __tablename__ = "pressure_events"

    event_id = Column(String(32), primary_key=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    ts_start = Column(DateTime(timezone=True), nullable=False)
    ts_end = Column(DateTime(timezone=True), nullable=True)
    severity = Column(String(16), nullable=False)  # low, medium, high
    pressure_kpa = Column(Float, nullable=False)
    sensor_id = Column(String(32), nullable=True)
    feed_status = Column(String(16), nullable=False, default="live")
    source_provenance = Column(String(64), default="official_sample", nullable=False)


class SensorFeed(Base):
    __tablename__ = "sensor_feeds"

    sensor_id = Column(String(32), primary_key=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    feed_status = Column(String(16), nullable=False, default="live")  # live, stale, offline
    last_live_at = Column(DateTime(timezone=True), nullable=False)
    status_updated_at = Column(DateTime(timezone=True), nullable=False)
    source_provenance = Column(String(64), default="official_sample", nullable=False)


class CriticalSite(Base):
    __tablename__ = "critical_sites"

    site_id = Column(String(32), primary_key=True)
    name = Column(String(128), nullable=False)
    site_type = Column(String(32), nullable=False)  # school, clinic, hospital, other
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    source_provenance = Column(String(64), default="official_sample", nullable=False)

    dma = relationship("DMA", back_populates="critical_sites")


class Crew(Base):
    __tablename__ = "crews"

    crew_id = Column(String(32), primary_key=True)
    crew_name = Column(String(128), nullable=False)
    crew_type = Column(String(32), nullable=False)  # acoustic_survey, excavation_repair, pressure_survey, meter_audit
    assignee_role = Column(String(64), nullable=True)
    shift = Column(String(16), nullable=False)  # day, night
    shift_start = Column(DateTime(timezone=True), nullable=False)
    shift_end = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(16), nullable=False)  # available, busy, off_shift
    base_zone_code = Column(String(16), nullable=True)
    max_jobs_per_shift = Column(Integer, default=2, nullable=False)
    source_provenance = Column(String(64), default="official_sample", nullable=False)


class LandmarkGazetteer(Base):
    __tablename__ = "landmark_gazetteer"

    landmark_id = Column(String(32), primary_key=True)
    landmark = Column(String(128), nullable=False)
    aliases = Column(JSON, nullable=False, default=list)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)


class CitizenReport(Base):
    __tablename__ = "citizen_reports"

    report_id = Column(String(32), primary_key=True)
    ts = Column(DateTime(timezone=True), nullable=False, index=True)
    channel = Column(String(32), nullable=False)  # app, call_center, social, ward_booth
    text = Column(Text, nullable=False)
    language = Column(String(16), nullable=False)  # bn, en, mixed
    landmark = Column(String(128), nullable=True)
    dma_id_hint = Column(String(32), nullable=True)
    resolved_dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=True, index=True)
    location_confidence = Column(Float, default=0.0, nullable=False)
    location_ambiguous = Column(Boolean, default=False, nullable=False)
    location_override_by = Column(String(64), nullable=True)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    duplicate_of = Column(String(32), nullable=True)
    inferred_duplicate_of = Column(String(32), nullable=True)
    cluster_id = Column(String(64), nullable=True, index=True)
    issue_category = Column(String(64), nullable=True)
    severity_est = Column(String(16), nullable=True)
    source_provenance = Column(String(64), default="official_sample", nullable=False)


class ComplaintCluster(Base):
    __tablename__ = "complaint_clusters"

    cluster_id = Column(String(64), primary_key=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=True, index=True)
    issue_category = Column(String(64), nullable=False)
    raw_report_count = Column(Integer, nullable=False, default=1)
    independent_evidence_count = Column(Integer, nullable=False, default=1)
    duplicate_count = Column(Integer, nullable=False, default=0)
    severity_est = Column(String(16), nullable=False, default="medium")
    mapping_reliability = Column(Float, nullable=False, default=0.5)
    is_ambiguous = Column(Boolean, nullable=False, default=False)
    representative_text = Column(Text, nullable=False)
    first_ts = Column(DateTime(timezone=True), nullable=False)
    last_ts = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class WorkOrder(Base):
    __tablename__ = "work_orders"

    wo_id = Column(String(32), primary_key=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    opened_at = Column(DateTime(timezone=True), nullable=False)
    type = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)  # open, assigned, in_progress, closed, escalated
    priority_hint = Column(String(16), nullable=True)
    sla_hours_remaining = Column(Float, nullable=True)
    assignee_role = Column(String(64), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    resolution_code = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    source_provenance = Column(String(64), default="official_sample", nullable=False)


class Case(Base):
    __tablename__ = "cases"

    case_id = Column(String(64), primary_key=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    wo_id = Column(String(32), ForeignKey("work_orders.wo_id"), nullable=True, unique=True)
    title = Column(String(200), nullable=False)
    suspected_issue = Column(String(128), nullable=False)
    priority_level = Column(String(16), nullable=False, default="medium")  # high, medium, low
    status = Column(String(32), nullable=False, default="detected", index=True)
    # detected -> reviewed -> assigned -> acknowledged -> in_progress -> escalated / resolved -> closed
    owner_username = Column(String(64), nullable=False, default="coordinator")
    owner_role = Column(String(32), nullable=False, default="coordinator")
    assigned_crew_id = Column(String(32), ForeignKey("crews.crew_id"), nullable=True, index=True)
    instructions = Column(Text, nullable=True)
    evidence_snapshot = Column(JSON, nullable=True)
    resolution_code = Column(String(64), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    closed_at = Column(DateTime(timezone=True), nullable=True)

    findings = relationship("FieldFinding", back_populates="case", cascade="all, delete-orphan")


class FieldFinding(Base):
    __tablename__ = "field_findings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(String(64), ForeignKey("cases.case_id"), nullable=False, index=True)
    crew_id = Column(String(32), ForeignKey("crews.crew_id"), nullable=False)
    submitted_by = Column(String(64), nullable=False)
    leak_found = Column(String(16), nullable=False)  # yes, no, uncertain
    pressure_issue_observed = Column(Boolean, default=False, nullable=False)
    visible_water = Column(Boolean, default=False, nullable=False)
    additional_inspection_required = Column(Boolean, default=False, nullable=False)
    recommended_status = Column(String(32), nullable=False)  # repair_needed, further_investigation, escalate, completed
    notes = Column(Text, nullable=True)
    attachment_path = Column(String(256), nullable=True)
    submitted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    case = relationship("Case", back_populates="findings")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String(32), nullable=False, index=True)
    entity_id = Column(String(64), nullable=False, index=True)
    action = Column(String(64), nullable=False)
    actor_username = Column(String(64), nullable=False)
    actor_role = Column(String(32), nullable=False)
    from_state = Column(String(64), nullable=True)
    to_state = Column(String(64), nullable=True)
    details = Column(JSON, nullable=True)
    correlation_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    run_id = Column(String(64), primary_key=True)
    source_name = Column(String(128), nullable=False)
    entity_type = Column(String(64), nullable=False)
    source_provenance = Column(String(64), nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    accepted_rows = Column(Integer, default=0, nullable=False)
    rejected_rows = Column(Integer, default=0, nullable=False)
    status = Column(String(32), nullable=False, default="completed")
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    triggered_by = Column(String(64), default="system", nullable=False)

    rejections = relationship("RejectedRecord", back_populates="run", cascade="all, delete-orphan")


class RejectedRecord(Base):
    __tablename__ = "rejected_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(64), ForeignKey("ingestion_runs.run_id"), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False)
    row_number = Column(Integer, nullable=False)
    raw_payload = Column(JSON, nullable=False)
    error_reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("IngestionRun", back_populates="rejections")


class IntelligenceSnapshot(Base):
    __tablename__ = "intelligence_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dma_id = Column(String(32), ForeignKey("dmas.dma_id"), nullable=False, index=True)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    replay_clock = Column(DateTime(timezone=True), nullable=False)
    model_versions = Column(JSON, nullable=False)
    policy_version = Column(String(32), nullable=False)
    temporal_output = Column(JSON, nullable=False)
    hydraulic_output = Column(JSON, nullable=False)
    nlp_output = Column(JSON, nullable=False)
    impact_output = Column(JSON, nullable=False)
    fusion_output = Column(JSON, nullable=False)
    rank_position = Column(Integer, nullable=False)
    operational_priority = Column(Float, nullable=False)
    issue_likelihood = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    degraded_mode = Column(Boolean, default=False, nullable=False)
    review_required = Column(Boolean, default=False, nullable=False)


class ScenarioReplay(Base):
    __tablename__ = "scenario_replays"

    replay_id = Column(String(64), primary_key=True)
    scenario_code = Column(String(32), nullable=False, index=True)
    applied_by = Column(String(64), nullable=False)
    replay_clock = Column(DateTime(timezone=True), nullable=False)
    affected_dmas = Column(JSON, nullable=False, default=list)
    before_summary = Column(JSON, nullable=False, default=dict)
    after_summary = Column(JSON, nullable=False, default=dict)
    audit_summary = Column(JSON, nullable=False, default=list)
    duration_ms = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SystemState(Base):
    __tablename__ = "system_state"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
