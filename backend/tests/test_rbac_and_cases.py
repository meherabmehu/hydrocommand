"""Tests for RBAC enforcement, case state machine, crew constraints, and field findings."""

from conftest import auth_header


def test_unauthenticated_blocked(client):
    assert client.get("/api/v1/queue").status_code == 401
    assert client.get("/api/v1/cases").status_code == 401
    assert client.get("/api/v1/admin/health").status_code == 401


def test_rbac_role_boundaries(client, tokens):
    # Analyst cannot create cases or toggle resilience
    assert (
        client.post(
            "/api/v1/cases",
            json={
                "dma_id": "DMA-GUL-014",
                "title": "Unauthorized analyst case",
                "suspected_issue": "physical_leak",
            },
            headers=auth_header(tokens["nrw_analyst"]),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/resilience/toggle",
            json={"disabled_roles": ["temporal"]},
            headers=auth_header(tokens["nrw_analyst"]),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/resilience/toggle",
            json={"disabled_roles": ["temporal"]},
            headers=auth_header(tokens["coordinator"]),
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/admin/ingestion", headers=auth_header(tokens["field_crew"])).status_code
        == 403
    )


def test_full_case_lifecycle_and_crew_isolation(client, tokens):
    assert (
        client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["admin"])).status_code
        == 200
    )

    # Coordinator creates case from priority queue
    cr = client.post(
        "/api/v1/cases",
        json={
            "dma_id": "DMA-MDP-007",
            "title": "Night acoustic leak check for Mirpur-10",
            "suspected_issue": "physical_leak",
            "priority_level": "high",
            "instructions": "Inspect main line along Section-10 road",
        },
        headers=auth_header(tokens["coordinator"]),
    )
    assert cr.status_code == 201, cr.text
    case_id = cr.json()["case_id"]
    assert cr.json()["status"] == "detected"

    # Coordinator reviews the case before dispatch
    rev = client.post(
        f"/api/v1/cases/{case_id}/transition",
        json={"target_status": "reviewed", "notes": "Evidence verified by coordinator"},
        headers=auth_header(tokens["coordinator"]),
    )
    assert rev.status_code == 200 and rev.json()["status"] == "reviewed"

    # Assigning busy crew CREW-N2 must be rejected (400)
    busy_assign = client.post(
        f"/api/v1/cases/{case_id}/assign",
        json={"crew_id": "CREW-N2", "instructions": "Should fail because CREW-N2 is busy", "human_approved": True},
        headers=auth_header(tokens["coordinator"]),
    )
    assert busy_assign.status_code == 400

    # Assigning available crew CREW-N1 succeeds
    ok_assign = client.post(
        f"/api/v1/cases/{case_id}/assign",
        json={"crew_id": "CREW-N1", "instructions": "Approved dispatch to CREW-N1", "human_approved": True},
        headers=auth_header(tokens["coordinator"]),
    )
    assert ok_assign.status_code == 200
    assert ok_assign.json()["status"] == "assigned"
    assert ok_assign.json()["assigned_crew_id"] == "CREW-N1"

    # Wrong crew (CREW-N2) cannot acknowledge or submit findings on CREW-N1's case (403)
    wrong_crew = client.post(
        f"/api/v1/cases/{case_id}/transition",
        json={"target_status": "acknowledged", "notes": "Unauthorized crew attempt"},
        headers=auth_header(tokens["field_crew_2"]),
    )
    assert wrong_crew.status_code == 403

    # Assigned crew (CREW-N1) acknowledges, starts work, and submits field findings
    ack = client.post(
        f"/api/v1/cases/{case_id}/transition",
        json={"target_status": "acknowledged", "notes": "On our way"},
        headers=auth_header(tokens["field_crew"]),
    )
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"

    prog = client.post(
        f"/api/v1/cases/{case_id}/transition",
        json={"target_status": "in_progress", "notes": "Acoustic logger active"},
        headers=auth_header(tokens["field_crew"]),
    )
    assert prog.status_code == 200 and prog.json()["status"] == "in_progress"

    finding = client.post(
        f"/api/v1/cases/{case_id}/findings",
        json={
            "leak_found": "yes",
            "pressure_issue_observed": True,
            "visible_water": True,
            "additional_inspection_required": False,
            "recommended_status": "completed",
            "notes": "Isolated and repaired 150mm main pipe joint leak",
        },
        headers=auth_header(tokens["field_crew"]),
    )
    assert finding.status_code == 200, finding.text
    assert finding.json()["case"]["status"] == "resolved"
    assert len(finding.json()["case"]["findings"]) == 1

    # Coordinator performs final closure
    closed = client.post(
        f"/api/v1/cases/{case_id}/transition",
        json={"target_status": "closed", "notes": "Verified night flow drop", "resolution_code": "leak_repaired"},
        headers=auth_header(tokens["coordinator"]),
    )
    assert closed.status_code == 200 and closed.json()["status"] == "closed"
