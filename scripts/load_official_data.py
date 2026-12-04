#!/usr/bin/env python3
"""Load the official Data_Pack baseline and verify invalid_ingest.csv rejection."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.db.database import Base, SessionLocal, engine
from app.ingestion.loader import ingest_csv_file, load_official_baseline


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        res = load_official_baseline(db, triggered_by="cli_loader")
        print("Official baseline load summary:")
        print(json.dumps(res, indent=2))

        # Run invalid_ingest.csv separately and verify all 6 invalid rows are rejected
        invalid_path = get_settings().official_data_dir / "samples" / "invalid_ingest.csv"
        inv_res = ingest_csv_file(
            db=db,
            entity_type="dma_metrics",
            file_path=invalid_path,
            source_provenance="invalid_ingest_test",
            triggered_by="cli_loader",
        )
        print("\nInvalid ingest test summary:")
        print(json.dumps(inv_res, indent=2))
        assert inv_res["accepted_rows"] == 0, "Expected 0 accepted rows from invalid_ingest.csv"
        assert inv_res["rejected_rows"] == 6, f"Expected 6 rejected rows, got {inv_res['rejected_rows']}"
        print("\nVerified: 6/6 invalid rows rejected and logged cleanly!")
    finally:
        db.close()


if __name__ == "__main__":
    main()
