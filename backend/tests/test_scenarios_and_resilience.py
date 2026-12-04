"""Tests for official scenarios A-E + B+C, model outage fallbacks, and read-only mode."""

from conftest import auth_header


def _by_dma(queue_list):
    return {item["dma_id"]: item for item in queue_list}


def test_all_official_scenarios_and_combined_bc(client, tokens):
    ah = auth_header(tokens["admin"])
    ch = auth_header(tokens["coordinator"])

    # Scenario A: Billing artifact on DMA-JTR-002
    ra = client.post("/api/v1/admin/scenarios/replay/A", json={"reset_first": True}, headers=ah)
    assert ra.status_code == 200
    qa = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])
    assert qa["DMA-JTR-002"]["suspected_issue"] == "billing_batch_artifact"
    assert qa["DMA-JTR-002"]["review_required"] is True
    assert qa["DMA-JTR-002"]["operational_priority"] < 45.0

    # Scenario B: Conflicting evidence (flat SCADA vs citizen reports) on DMA-DHN-003
    rb = client.post("/api/v1/admin/scenarios/replay/B", json={"reset_first": True}, headers=ah)
    assert rb.status_code == 200
    qb = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])
    assert qb["DMA-DHN-003"]["conflict_detected"] is True
    assert qb["DMA-DHN-003"]["confidence"] <= 0.55
    assert qb["DMA-DHN-003"]["data_freshness"]["feed_status"] == "live"

    # Scenario C: Stale/offline degraded mode preserving original timestamps
    rc = client.post("/api/v1/admin/scenarios/replay/C", json={"reset_first": True}, headers=ah)
    assert rc.status_code == 200
    qc = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])
    assert qc["DMA-GUL-014"]["data_freshness"]["feed_status"] == "stale"
    assert qc["DMA-GUL-014"]["degraded_mode"] is True
    assert qc["DMA-GUL-014"]["data_freshness"]["latest_metric_ts"].startswith("2025-12-01T00:00:00")
    assert qc["DMA-MDP-007"]["data_freshness"]["feed_status"] == "offline"
    assert qc["DMA-MDP-007"]["degraded_mode"] is True
    assert qc["DMA-DHN-003"]["data_freshness"]["feed_status"] == "live"

    # Combined B+C: Conflict + Degraded coexist cleanly
    rbc = client.post("/api/v1/admin/scenarios/replay/B+C", json={"reset_first": True}, headers=ah)
    assert rbc.status_code == 200
    qbc = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])
    assert qbc["DMA-DHN-003"]["conflict_detected"] is True
    assert qbc["DMA-GUL-014"]["data_freshness"]["feed_status"] == "stale"
    assert qbc["DMA-MDP-007"]["data_freshness"]["feed_status"] == "offline"

    # Scenario D: Heat-wave demand surge + combined real leak on DMA-MDP-007
    rd = client.post("/api/v1/admin/scenarios/replay/D", json={"reset_first": True}, headers=ah)
    assert rd.status_code == 200
    qd = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])
    assert qd["DMA-MDP-007"]["suspected_issue"] in ("combined_leak_and_demand", "physical_leak")
    assert qd["DMA-MDP-007"]["operational_priority"] >= 60.0

    # Scenario E: Field resolution loop lowers DMA-GUL-014 priority & syncs WO-8831
    client.post("/api/v1/admin/scenarios/reset", headers=ah)
    before_gul = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])["DMA-GUL-014"]
    re = client.post("/api/v1/admin/scenarios/replay/E", json={"reset_first": False}, headers=ah)
    assert re.status_code == 200
    after_gul = _by_dma(client.get("/api/v1/queue", headers=ch).json()["queue"])["DMA-GUL-014"]
    assert after_gul["operational_priority"] < before_gul["operational_priority"] - 20.0
    assert after_gul["rank"] > before_gul["rank"]


def test_individual_model_outage_and_readonly_degraded_mode(client, tokens):
    ah = auth_header(tokens["admin"])
    ch = auth_header(tokens["coordinator"])

    client.post("/api/v1/admin/scenarios/reset", headers=ah)

    for role_key, expected_missing in [
        ("temporal", "temporal_water_loss"),
        ("hydraulic", "hydraulic_operational_stress"),
        ("nlp", "citizen_report_nlp"),
        ("impact", "impact_optimizer_fallback"),
    ]:
        t = client.post(
            "/api/v1/admin/resilience/toggle",
            json={"disabled_roles": [role_key], "read_only_mode": False},
            headers=ah,
        )
        assert t.status_code == 200
        q = client.get("/api/v1/queue", headers=ch)
        assert q.status_code == 200
        items = q.json()["queue"]
        assert len(items) == 8
        assert expected_missing in items[0]["missing_roles"]

    # Enable read-only degraded mode: reads succeed, writes safely return 503
    client.post(
        "/api/v1/admin/resilience/toggle",
        json={"disabled_roles": [], "read_only_mode": True},
        headers=ah,
    )
    assert client.get("/api/v1/queue", headers=ch).status_code == 200
    blocked_write = client.post(
        "/api/v1/cases",
        json={"dma_id": "DMA-GUL-014", "title": "Blocked in RO", "suspected_issue": "physical_leak"},
        headers=ch,
    )
    assert blocked_write.status_code == 503

    # Restore normal healthy mode
    client.post(
        "/api/v1/admin/resilience/toggle",
        json={"disabled_roles": [], "read_only_mode": False},
        headers=ah,
    )
    client.post("/api/v1/admin/scenarios/reset", headers=ah)
