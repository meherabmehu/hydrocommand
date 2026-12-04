#!/usr/bin/env python3
"""
HydroCommand — Official Scenario Replay & Ingestion CLI.

Examples:
  python3 scripts/replay_scenario.py --reset
  python3 scripts/replay_scenario.py --scenario B --reset-first
  python3 scripts/replay_scenario.py --scenario C --reset-first
  python3 scripts/replay_scenario.py --scenario B+C --reset-first
  python3 scripts/replay_scenario.py --scenario E --reset-first
  python3 scripts/replay_scenario.py --invalid-sample
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.db.database import Base, SessionLocal, engine
from app.fusion.engine import AdaptiveFusionEngine
from app.ingestion.loader import ingest_csv_file
from app.scenarios.replay import apply_scenario, reset_to_baseline


def main() -> int:
    parser = argparse.ArgumentParser(description="HydroCommand Official Scenario Replay & Validation CLI")
    parser.add_argument(
        "--scenario",
        choices=["A", "B", "C", "D", "E", "B+C"],
        help="Official scenario code to replay through the real ingestion & fusion pipeline",
    )
    parser.add_argument("--reset", action="store_true", help="Reset database to official Data_Pack + 90d baseline")
    parser.add_argument(
        "--reset-first",
        action="store_true",
        help="Reset to clean baseline before applying --scenario",
    )
    parser.add_argument(
        "--invalid-sample",
        action="store_true",
        help="Run official samples/invalid_ingest.csv against JSON Schema Draft 2020-12 validator",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    args = parser.parse_args()

    if not any([args.scenario, args.reset, args.invalid_sample]):
        parser.print_help()
        return 1

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    fusion = AdaptiveFusionEngine()
    settings = get_settings()

    try:
        out = {}
        if args.reset and not args.scenario:
            out["reset"] = reset_to_baseline(db, fusion, actor_username="cli_operator", actor_role="admin")

        if args.invalid_sample:
            inv_path = settings.official_data_dir / "samples" / "invalid_ingest.csv"
            out["invalid_sample"] = ingest_csv_file(
                db=db,
                entity_type="dma_metrics",
                file_path=inv_path,
                source_provenance="cli_invalid_test",
                triggered_by="cli_operator",
            )

        if args.scenario:
            res = apply_scenario(
                db=db,
                fusion=fusion,
                scenario_code=args.scenario,
                actor_username="cli_operator",
                actor_role="admin",
                reset_first=args.reset_first,
            )
            out["scenario"] = {
                "replay_id": res["replay_id"],
                "scenario_code": res["scenario_code"],
                "active_scenarios": res["active_scenarios"],
                "replay_clock": res["replay_clock"],
                "global_ingest_status": res["global_ingest_status"],
                "affected_dmas": res["affected_dmas"],
                "diffs": res["diffs"],
                "audit_steps": res["audit_steps"],
                "duration_ms": res["duration_ms"],
            }

        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            if "reset" in out:
                r = out["reset"]
                print(f"[RESET] {r['replay_id']} completed in {r['duration_ms']} ms (90d baseline rows: {r['historical_90d_loaded']})")
            if "invalid_sample" in out:
                iv = out["invalid_sample"]
                print(f"[INVALID SAMPLE] total={iv['total_rows']} accepted={iv['accepted_rows']} rejected={iv['rejected_rows']} status={iv['status']}")
            if "scenario" in out:
                sc = out["scenario"]
                print(f"[SCENARIO {sc['scenario_code']}] {sc['replay_id']} | clock={sc['replay_clock']} | global_ingest={sc['global_ingest_status']} | {sc['duration_ms']} ms")
                for step in sc["audit_steps"]:
                    print(f"  - {step}")
                for dma_id, d in sc["diffs"].items():
                    b, a = d["before"], d["after"]
                    print(
                        f"  * {dma_id}: rank #{b.get('rank')}->{a.get('rank')} | "
                        f"prio {b.get('operational_priority')}->{a.get('operational_priority')} | "
                        f"conf {b.get('confidence')}->{a.get('confidence')} | "
                        f"issue={a.get('suspected_issue')} | feed={a.get('feed_status')} | conflict={a.get('conflict_detected')}"
                    )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
