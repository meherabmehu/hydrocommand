from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional, Tuple
from jsonschema import Draft202012Validator, FormatChecker

from app.core.config import get_settings


def parse_iso_utc(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or empty timestamp")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean_nullable(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.lower() == "null" or s.lower() == "none":
        return None
    return s


def parse_float_field(val: Any, field_name: str, required: bool = True) -> Optional[float]:
    cleaned = clean_nullable(val)
    if cleaned is None:
        if required:
            raise ValueError(f"Field '{field_name}' is required and cannot be empty")
        return None
    try:
        return float(cleaned)
    except ValueError:
        raise ValueError(f"Field '{field_name}' must be a valid number, got '{cleaned}'")


def parse_int_field(val: Any, field_name: str, required: bool = False) -> Optional[int]:
    cleaned = clean_nullable(val)
    if cleaned is None:
        if required:
            raise ValueError(f"Field '{field_name}' is required and cannot be empty")
        return None
    try:
        return int(float(cleaned))
    except ValueError:
        raise ValueError(f"Field '{field_name}' must be an integer, got '{cleaned}'")


def normalize_csv_row(entity_type: str, raw_row: dict[str, Any]) -> Tuple[Optional[dict[str, Any]], Optional[str]]:
    """Convert raw CSV string dictionary into schema-typed dictionary, handling known Data_Pack quirks."""
    try:
        if entity_type == "dma_master":
            return {
                "dma_id": (raw_row.get("dma_id") or "").strip(),
                "name": (raw_row.get("name") or "").strip(),
                "zone_code": (raw_row.get("zone_code") or "").strip(),
                "centroid_lat": parse_float_field(raw_row.get("centroid_lat"), "centroid_lat", True),
                "centroid_lon": parse_float_field(raw_row.get("centroid_lon"), "centroid_lon", True),
                "population_est": parse_int_field(raw_row.get("population_est"), "population_est", False) or 0,
                "pipe_km_est": parse_float_field(raw_row.get("pipe_km_est"), "pipe_km_est", False) or 0.0,
                "parent_dma_id": clean_nullable(raw_row.get("parent_dma_id")),
            }, None

        if entity_type == "dma_metrics":
            raw_flags = clean_nullable(raw_row.get("data_quality_flags"))
            flags = [f.strip() for f in raw_flags.split("|") if f.strip()] if raw_flags else []
            dma_id = (raw_row.get("dma_id") or "").strip()
            if not dma_id:
                return None, "Field 'dma_id' is required and cannot be empty"
            ts_str = (raw_row.get("ts") or "").strip()
            # Verify ISO date-time strictly
            try:
                parse_iso_utc(ts_str)
            except Exception:
                return None, f"Invalid ISO-8601 UTC timestamp '{ts_str}' in field 'ts'"
            obj = {
                "dma_id": dma_id,
                "ts": ts_str,
                "metered_consumption_kl": parse_float_field(
                    raw_row.get("metered_consumption_kl"), "metered_consumption_kl", True
                ),
                "night_flow_kl_h": parse_float_field(
                    raw_row.get("night_flow_kl_h"), "night_flow_kl_h", True
                ),
                "inflow_kl": parse_float_field(raw_row.get("inflow_kl"), "inflow_kl", True),
                "data_quality_flags": flags,
                "ground_truth_tag": clean_nullable(raw_row.get("ground_truth_tag")),
            }
            return obj, None

        if entity_type == "citizen_reports":
            ts_str = (raw_row.get("ts") or "").strip()
            parse_iso_utc(ts_str)
            return {
                "report_id": (raw_row.get("report_id") or "").strip(),
                "ts": ts_str,
                "channel": (raw_row.get("channel") or "").strip(),
                "text": (raw_row.get("text") or "").strip(),
                "language": (raw_row.get("language") or "").strip(),
                "landmark": clean_nullable(raw_row.get("landmark")),
                "dma_id_hint": clean_nullable(raw_row.get("dma_id_hint")),
                "lat": parse_float_field(raw_row.get("lat"), "lat", False),
                "lon": parse_float_field(raw_row.get("lon"), "lon", False),
                "duplicate_of": clean_nullable(raw_row.get("duplicate_of")),
            }, None

        if entity_type == "work_orders":
            opened_at = (raw_row.get("opened_at") or "").strip()
            parse_iso_utc(opened_at)
            closed_at = clean_nullable(raw_row.get("closed_at"))
            if closed_at:
                parse_iso_utc(closed_at)
            obj = {
                "wo_id": (raw_row.get("wo_id") or "").strip(),
                "dma_id": (raw_row.get("dma_id") or "").strip(),
                "opened_at": opened_at,
                "type": (raw_row.get("type") or "").strip(),
                "status": (raw_row.get("status") or "").strip(),
                "priority_hint": clean_nullable(raw_row.get("priority_hint")) or "medium",
                "sla_hours_remaining": parse_float_field(
                    raw_row.get("sla_hours_remaining"), "sla_hours_remaining", False
                ),
                "assignee_role": clean_nullable(raw_row.get("assignee_role")),
                "closed_at": closed_at,
                "resolution_code": clean_nullable(raw_row.get("resolution_code")),
                "notes": clean_nullable(raw_row.get("notes")),
            }
            if obj["sla_hours_remaining"] is None:
                del obj["sla_hours_remaining"]
            return obj, None

        if entity_type == "pressure_events":
            ts_start = (raw_row.get("ts_start") or "").strip()
            parse_iso_utc(ts_start)
            ts_end = clean_nullable(raw_row.get("ts_end"))
            if ts_end:
                parse_iso_utc(ts_end)
            return {
                "event_id": (raw_row.get("event_id") or "").strip(),
                "dma_id": (raw_row.get("dma_id") or "").strip(),
                "ts_start": ts_start,
                "ts_end": ts_end,
                "severity": (raw_row.get("severity") or "").strip(),
                "pressure_kpa": parse_float_field(raw_row.get("pressure_kpa"), "pressure_kpa", True),
                "sensor_id": clean_nullable(raw_row.get("sensor_id")) or "SNS-UNKNOWN",
                "feed_status": clean_nullable(raw_row.get("feed_status")) or "live",
            }, None

        if entity_type == "critical_sites":
            return {
                "site_id": (raw_row.get("site_id") or "").strip(),
                "name": (raw_row.get("name") or "").strip(),
                "site_type": (raw_row.get("site_type") or "").strip(),
                "dma_id": (raw_row.get("dma_id") or "").strip(),
                "lat": parse_float_field(raw_row.get("lat"), "lat", True),
                "lon": parse_float_field(raw_row.get("lon"), "lon", True),
            }, None

        if entity_type == "crews":
            shift_start = (raw_row.get("shift_start") or "").strip()
            shift_end = (raw_row.get("shift_end") or "").strip()
            parse_iso_utc(shift_start)
            parse_iso_utc(shift_end)
            return {
                "crew_id": (raw_row.get("crew_id") or "").strip(),
                "crew_name": (raw_row.get("crew_name") or "").strip(),
                "crew_type": (raw_row.get("crew_type") or "").strip(),
                "assignee_role": clean_nullable(raw_row.get("assignee_role")),
                "shift": (raw_row.get("shift") or "").strip(),
                "shift_start": shift_start,
                "shift_end": shift_end,
                "status": (raw_row.get("status") or "").strip(),
                "base_zone_code": clean_nullable(raw_row.get("base_zone_code")),
                "max_jobs_per_shift": parse_int_field(
                    raw_row.get("max_jobs_per_shift"), "max_jobs_per_shift", False
                ) or 2,
            }, None

        if entity_type == "landmark_gazetteer":
            return {
                "landmark_id": (raw_row.get("landmark_id") or "").strip(),
                "landmark": (raw_row.get("landmark") or "").strip(),
                "aliases": (raw_row.get("aliases") or "").strip(),
                "dma_id": (raw_row.get("dma_id") or "").strip(),
                "lat": parse_float_field(raw_row.get("lat"), "lat", True),
                "lon": parse_float_field(raw_row.get("lon"), "lon", True),
            }, None

        return dict(raw_row), None
    except ValueError as exc:
        return None, str(exc)


class OfficialSchemaValidator:
    def __init__(self, schemas_dir: Optional[Path] = None):
        settings = get_settings()
        self.schemas_dir = schemas_dir or (settings.official_data_dir / "schemas")
        self._validators: dict[str, Draft202012Validator] = {}
        self._load_schemas()

    def _load_schemas(self):
        for schema_path in sorted(self.schemas_dir.glob("*.schema.json")):
            entity = schema_path.name.replace(".schema.json", "")
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            self._validators[entity] = Draft202012Validator(
                schema, format_checker=FormatChecker()
            )

    def validate_record(
        self,
        entity_type: str,
        payload: dict[str, Any],
        known_dma_ids: Optional[set[str]] = None,
    ) -> Optional[str]:
        validator = self._validators.get(entity_type)
        if not validator:
            return f"No schema registered for entity_type '{entity_type}'"

        errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
        if errors:
            err = errors[0]
            field = ".".join(str(p) for p in err.path) if err.path else "record"
            return f"Schema violation at '{field}': {err.message}"

        # Foreign-key check against official dma_master
        if known_dma_ids is not None and entity_type in (
            "dma_metrics",
            "work_orders",
            "pressure_events",
            "critical_sites",
            "landmark_gazetteer",
        ):
            dma_id = payload.get("dma_id")
            if dma_id not in known_dma_ids:
                return f"Foreign-key violation: unknown dma_id '{dma_id}' not in dma_master"

        if entity_type == "dma_metrics" and not payload.get("data_quality_flags"):
            return "Schema violation at 'data_quality_flags': at least one valid flag is required"

        return None
