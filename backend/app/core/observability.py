from collections import deque
from datetime import datetime, timezone
import json
import logging
import re
import time
import uuid

from fastapi import Request, Response
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
import numpy as np

# Prometheus Metrics
HTTP_REQUESTS_TOTAL = Counter(
    "hydrocommand_http_requests_total",
    "Total HTTP requests processed",
    ["method", "path", "status"],
)
HTTP_REQUEST_LATENCY = Histogram(
    "hydrocommand_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
INGEST_REJECTED_TOTAL = Counter(
    "hydrocommand_ingest_rejected_rows_total",
    "Total invalid rows rejected during ingestion",
)
FALLBACK_ACTIVATIONS_TOTAL = Counter(
    "hydrocommand_fallback_activations_total",
    "Total model or ranker fallback activations",
)
SCENARIO_REPLAYS_TOTAL = Counter(
    "hydrocommand_scenario_replays_total",
    "Total official scenario replays executed",
    ["scenario"],
)
DEGRADED_DMAS_GAUGE = Gauge(
    "hydrocommand_degraded_dmas",
    "Current count of DMAs operating in degraded mode",
)

SECRET_RE = re.compile(r"(ghp_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9._-]+|password['\"]?\s*[:=]\s*['\"]?[^\s,'\"]+)", re.I)
PHONE_RE = re.compile(r"\b(\+?88)?01[3-9]\d{8}\b")


def redact_sensitive(text: str) -> str:
    s = SECRET_RE.sub("[REDACTED_SECRET]", str(text))
    s = PHONE_RE.sub("[REDACTED_PHONE]", s)
    return s


class RuntimeTelemetry:
    """In-memory bounded telemetry ring buffer powering Admin System Health with real measurements."""

    def __init__(self, maxlen: int = 2000):
        self.started_at = datetime.now(timezone.utc)
        self.total_requests = 0
        self.total_errors = 0
        self.latencies_ms: deque[float] = deque(maxlen=maxlen)
        self.recent_events: deque[dict] = deque(maxlen=100)
        self.fallback_count = 0

    def record_request(self, method: str, path: str, status_code: int, duration_ms: float, corr_id: str):
        self.total_requests += 1
        if status_code >= 500:
            self.total_errors += 1
        self.latencies_ms.append(duration_ms)
        if status_code >= 400 or duration_ms > 500:
            self.recent_events.appendleft({
                "ts": datetime.now(timezone.utc).isoformat(),
                "level": "error" if status_code >= 500 else "warning",
                "correlation_id": corr_id,
                "message": redact_sensitive(f"{method} {path} -> {status_code} ({duration_ms:.1f}ms)"),
            })

    def log_event(self, level: str, message: str, correlation_id: str = ""):
        self.recent_events.appendleft({
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "correlation_id": correlation_id,
            "message": redact_sensitive(message),
        })

    def summary(self) -> dict:
        lats = list(self.latencies_ms)
        if lats:
            p50 = float(np.percentile(lats, 50))
            p95 = float(np.percentile(lats, 95))
            p99 = float(np.percentile(lats, 99))
            avg = float(np.mean(lats))
        else:
            p50 = p95 = p99 = avg = 0.0
        uptime_s = (datetime.now(timezone.utc) - self.started_at).total_seconds()
        return {
            "uptime_seconds": round(uptime_s, 1),
            "total_requests": self.total_requests,
            "total_server_errors": self.total_errors,
            "error_rate_pct": round((self.total_errors / max(1, self.total_requests)) * 100.0, 2),
            "latency_ms": {
                "avg": round(avg, 2),
                "p50": round(p50, 2),
                "p95": round(p95, 2),
                "p99": round(p99, 2),
            },
            "fallback_activations": self.fallback_count,
            "recent_events": list(self.recent_events)[:30],
        }


telemetry = RuntimeTelemetry()

logger = logging.getLogger("hydrocommand")
if not logger.handlers:
    handler = logging.StreamHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def log_json(level: str, event: str, **kwargs):
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "event": event,
        **{k: redact_sensitive(v) if isinstance(v, str) else v for k, v in kwargs.items()},
    }
    line = json.dumps(payload, default=str)
    if level == "ERROR":
        logger.error(line)
    elif level == "WARNING":
        logger.warning(line)
    else:
        logger.info(line)


async def observability_middleware(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    path = request.url.path
    # Normalize dynamic IDs for low-cardinality Prometheus labels
    norm_path = re.sub(r"/(DMA-[A-Z0-9-]+|CASE-[A-Z0-9-]+|RPT-[A-Z0-9-]+|WO-[0-9]+)", "/:id", path)
    try:
        response: Response = await call_next(request)
        status_code = response.status_code
    except Exception as exc:
        dur_ms = (time.perf_counter() - t0) * 1000.0
        HTTP_REQUESTS_TOTAL.labels(request.method, norm_path, "500").inc()
        HTTP_REQUEST_LATENCY.labels(request.method, norm_path).observe(dur_ms / 1000.0)
        telemetry.record_request(request.method, path, 500, dur_ms, corr_id)
        log_json("ERROR", "unhandled_exception", method=request.method, path=path, error=str(exc), correlation_id=corr_id)
        raise

    dur_ms = (time.perf_counter() - t0) * 1000.0
    HTTP_REQUESTS_TOTAL.labels(request.method, norm_path, str(status_code)).inc()
    HTTP_REQUEST_LATENCY.labels(request.method, norm_path).observe(dur_ms / 1000.0)
    telemetry.record_request(request.method, path, status_code, dur_ms, corr_id)
    response.headers["X-Correlation-ID"] = corr_id
    return response


def prometheus_metrics_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
