#!/usr/bin/env python3
"""Real concurrency load test against live HydroCommand FastAPI server (10, 25, 50 users).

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

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT_PATH = Path(__file__).resolve().parents[1] / "reports" / "load_test_results.json"

LEVELS = [
    {"concurrency": 10, "requests_per_user": 8},
    {"concurrency": 25, "requests_per_user": 6},
    {"concurrency": 50, "requests_per_user": 5},
]


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = idx - lo
    return round(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac, 2)


async def run_level(concurrency: int, requests_per_user: int, coord_token: str, admin_token: str):
    endpoints = [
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

    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=BASE_URL, limits=limits, timeout=30.0) as client:
        async def worker(uid: int):
            nonlocal errors
            for step in range(requests_per_user):
                method, path, tok = endpoints[(uid + step) % len(endpoints)]
                headers = {"Authorization": f"Bearer {tok}"} if tok else {}
                t0 = time.perf_counter()
                try:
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

        t_start = time.perf_counter()
        await asyncio.gather(*(worker(i) for i in range(concurrency)))
        wall_sec = max(0.001, time.perf_counter() - t_start)

    latencies_ms.sort()
    total = len(latencies_ms)
    return {
        "concurrency": concurrency,
        "requests_per_user": requests_per_user,
        "total_requests": total,
        "wall_time_sec": round(wall_sec, 3),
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
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as client:
        # Warm-up check
        h = await client.get("/ready")
        h.raise_for_status()
        coord_tok = (await client.post("/api/v1/auth/demo/coordinator")).json()["access_token"]
        admin_tok = (await client.post("/api/v1/auth/demo/admin")).json()["access_token"]
        # Prime queue cache once like a live control room
        await client.get("/api/v1/queue", headers={"Authorization": f"Bearer {coord_tok}"})

    results = []
    for cfg in LEVELS:
        res = await run_level(cfg["concurrency"], cfg["requests_per_user"], coord_tok, admin_tok)
        results.append(res)
        print(
            f"[Concurrency={res['concurrency']:2d}] Reqs={res['total_requests']:3d} "
            f"RPS={res['throughput_rps']:6.1f} p50={res['p50_ms']:6.1f}ms "
            f"p95={res['p95_ms']:6.1f}ms p99={res['p99_ms']:6.1f}ms Errors={res['errors']}"
        )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "target_url": BASE_URL,
        "environment": "CPU-only sandbox (2 vCPU, 1.9 GiB RAM, FastAPI + SQLite WAL, uvicorn)",
        "endpoints_tested": [
            "/health",
            "/api/v1/dashboard",
            "/api/v1/queue",
            "/api/v1/map",
            "/api/v1/cases",
            "/api/v1/analytics/timeseries?dma_id=DMA-GUL-014",
            "/api/v1/reports",
            "/api/v1/admin/health",
        ],
        "levels": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved real load test report to {OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
