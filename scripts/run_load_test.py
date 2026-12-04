#!/usr/bin/env python3
"""Sustained concurrency load test against live HydroCommand FastAPI server.

Runs sustained time-boxed stages (default 30s each at 10, 25, and 50 concurrent users)
plus a sustained mixed read/write concurrency stage (case creation + live operational reads).
Measures real HTTP latency percentiles (p50, p95, p99, max), throughput (req/s),
status codes, and error rates without fabricating any numbers.
Saves structured results to reports/load_test_results.json.
"""

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time

import httpx

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8100"
STAGE_DURATION_S = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
ENV_LABEL = (
    sys.argv[3]
    if len(sys.argv) > 3
    else "CPU-only sandbox (2 vCPU, 1.9 GiB RAM, FastAPI + PostgreSQL 17.12, uvicorn)"
)
OUT_PATH = Path(__file__).resolve().parents[1] / "reports" / "load_test_results.json"

READ_LEVELS = [10, 25, 50]


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = idx - lo
    return round(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac, 2)


async def run_sustained_stage(
    concurrency: int,
    duration_sec: float,
    coord_token: str,
    admin_token: str,
    include_writes: bool = False,
) -> dict:
    read_endpoints = [
        ("GET", "/health", None),
        ("GET", "/api/v1/dashboard", coord_token),
        ("GET", "/api/v1/queue", coord_token),
        ("GET", "/api/v1/map", coord_token),
        ("GET", "/api/v1/cases", coord_token),
        ("GET", "/api/v1/analytics/timeseries?dma_id=DMA-GUL-014", coord_token),
        ("GET", "/api/v1/reports", coord_token),
        ("GET", "/api/v1/admin/health", admin_token),
    ]

    latencies_ms: list[float] = []
    status_counts: dict[str, int] = {}
    errors = 0
    writes_completed = 0

    limits = httpx.Limits(max_connections=concurrency + 16, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=BASE_URL, limits=limits, timeout=30.0) as client:
        t_start = time.perf_counter()
        deadline = t_start + duration_sec

        async def worker(uid: int):
            nonlocal errors, writes_completed
            step = 0
            while time.perf_counter() < deadline:
                is_write = include_writes and ((uid + step) % 5 == 0)
                t0 = time.perf_counter()
                try:
                    if is_write:
                        resp = await client.post(
                            "/api/v1/cases",
                            headers={"Authorization": f"Bearer {coord_token}"},
                            json={
                                "dma_id": "DMA-GUL-014",
                                "title": f"Load-test verification {uid}-{step}",
                                "suspected_issue": "persistent_physical_leak",
                                "priority_level": "medium",
                                "instructions": "Automated mixed-load concurrency check.",
                            },
                        )
                        if resp.status_code < 400:
                            writes_completed += 1
                    else:
                        method, path, tok = read_endpoints[(uid + step) % len(read_endpoints)]
                        headers = {"Authorization": f"Bearer {tok}"} if tok else {}
                        resp = await client.request(method, path, headers=headers)
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies_ms.append(dt_ms)
                    code = str(resp.status_code)
                    status_counts[code] = status_counts.get(code, 0) + 1
                    if resp.status_code >= 400:
                        errors += 1
                except Exception:
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies_ms.append(dt_ms)
                    status_counts["exception"] = status_counts.get("exception", 0) + 1
                    errors += 1
                step += 1

        await asyncio.gather(*(worker(i) for i in range(concurrency)))
        wall_sec = max(0.001, time.perf_counter() - t_start)

    latencies_ms.sort()
    total = len(latencies_ms)
    return {
        "stage": "mixed_read_write" if include_writes else f"sustained_read_{concurrency}u",
        "concurrency": concurrency,
        "target_duration_sec": duration_sec,
        "wall_time_sec": round(wall_sec, 3),
        "total_requests": total,
        "writes_completed": writes_completed,
        "throughput_rps": round(total / wall_sec, 2),
        "p50_ms": percentile(latencies_ms, 50),
        "p95_ms": percentile(latencies_ms, 95),
        "p99_ms": percentile(latencies_ms, 99),
        "mean_ms": round(statistics.mean(latencies_ms), 2) if latencies_ms else 0.0,
        "max_ms": round(latencies_ms[-1], 2) if latencies_ms else 0.0,
        "errors": errors,
        "error_rate_pct": round((errors / max(1, total)) * 100.0, 2),
        "status_counts": status_counts,
    }


async def main():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=20.0) as client:
        h = await client.get("/ready")
        h.raise_for_status()
        coord_tok = (await client.post("/api/v1/auth/demo/coordinator")).json()["access_token"]
        admin_tok = (await client.post("/api/v1/auth/demo/admin")).json()["access_token"]
        # Prime queue cache once like a live control room
        await client.get("/api/v1/queue", headers={"Authorization": f"Bearer {coord_tok}"})

    results = []
    for conc in READ_LEVELS:
        res = await run_sustained_stage(conc, STAGE_DURATION_S, coord_tok, admin_tok, include_writes=False)
        results.append(res)
        print(
            f"[Sustained Read | {res['concurrency']:2d}u | {res['wall_time_sec']:5.1f}s] "
            f"Reqs={res['total_requests']:5d} RPS={res['throughput_rps']:6.1f} "
            f"p50={res['p50_ms']:6.1f}ms p95={res['p95_ms']:6.1f}ms p99={res['p99_ms']:6.1f}ms Errors={res['errors']}"
        )

    mixed_dur = max(15.0, min(20.0, STAGE_DURATION_S))
    mixed_res = await run_sustained_stage(20, mixed_dur, coord_tok, admin_tok, include_writes=True)
    results.append(mixed_res)
    print(
        f"[Mixed Read+Write | {mixed_res['concurrency']:2d}u | {mixed_res['wall_time_sec']:5.1f}s] "
        f"Reqs={mixed_res['total_requests']:5d} Writes={mixed_res['writes_completed']:4d} "
        f"RPS={mixed_res['throughput_rps']:6.1f} p50={mixed_res['p50_ms']:6.1f}ms "
        f"p95={mixed_res['p95_ms']:6.1f}ms p99={mixed_res['p99_ms']:6.1f}ms Errors={mixed_res['errors']}"
    )

    # Restore clean baseline state after write-concurrency stage
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        r_reset = await client.post(
            "/api/v1/admin/scenarios/reset",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        r_reset.raise_for_status()

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "target_url": BASE_URL,
        "environment": ENV_LABEL,
        "stage_duration_sec": STAGE_DURATION_S,
        "endpoints_tested": [
            "GET /health",
            "GET /api/v1/dashboard",
            "GET /api/v1/queue",
            "GET /api/v1/map",
            "GET /api/v1/cases",
            "GET /api/v1/analytics/timeseries?dma_id=DMA-GUL-014",
            "GET /api/v1/reports",
            "GET /api/v1/admin/health",
            "POST /api/v1/cases (mixed write stage)",
        ],
        "levels": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved sustained load test report to {OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
