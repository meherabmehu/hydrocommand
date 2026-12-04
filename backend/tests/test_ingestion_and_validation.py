"""Tests for official Data_Pack ingestion, quirks normalization, and schema rejection."""

from conftest import auth_header


def test_health_ready_metrics(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    rd = client.get("/ready")
    assert rd.status_code == 200
    assert rd.json()["status"] == "ready"
    assert rd.json()["dmas_loaded"] == 8

    m = client.get("/metrics")
    assert m.status_code == 200
    assert "hydrocommand_http_requests_total" in m.text


def test_official_invalid_ingest_rejected_safely(client, tokens):
    r = client.post(
        "/api/v1/admin/ingestion/run-invalid-sample",
        headers=auth_header(tokens["admin"]),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["accepted_rows"] == 0
    assert body["rejected_rows"] == 6
    assert body["status"] == "completed_with_rejections"

    csv_r = client.get(
        "/api/v1/admin/ingestion/rejected.csv",
        headers=auth_header(tokens["admin"]),
    )
    assert csv_r.status_code == 200
    assert "dma_metrics" in csv_r.text
    assert len(csv_r.text.strip().splitlines()) >= 7


def test_reports_preserve_raw_and_support_audited_override(client, tokens):
    r = client.get("/api/v1/reports", headers=auth_header(tokens["nrw_analyst"]))
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["total_reports"] >= body["summary"]["unique_reports"]
    assert body["summary"]["total_reports"] >= 5

    first = body["reports"][0]
    first_id = first["report_id"]
    orig_dma = first["resolved_dma_id"]

    patch = client.patch(
        f"/api/v1/reports/{first_id}/location",
        json={"dma_id": "DMA-UTT-011", "reason": "Pytest landmark verification"},
        headers=auth_header(tokens["nrw_analyst"]),
    )
    assert patch.status_code == 200
    assert patch.json()["resolved_dma_id"] == "DMA-UTT-011"

    # Restore original DMA cleanly
    client.patch(
        f"/api/v1/reports/{first_id}/location",
        json={"dma_id": orig_dma, "reason": "Restore after pytest"},
        headers=auth_header(tokens["nrw_analyst"]),
    )
