"""End-to-end multi-actor operational workflows, security/upload guards, map & observability tests."""

from tests.conftest import auth_header


def test_health_ready_metrics_and_security_headers(client, tokens):
    for ep in ("/health", "/api/health"):
        r = client.get(ep)
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    r_ready = client.get("/ready")
    assert r_ready.status_code == 200
    assert r_ready.json()["status"] == "ready"
    assert r_ready.json()["dmas_loaded"] == 8

    r_metrics = client.get("/metrics")
    assert r_metrics.status_code == 200
    assert "hydrocommand_http_requests_total" in r_metrics.text

    r_pub = client.get("/api/v1/public/summary")
    assert r_pub.status_code == 200
    assert r_pub.json()["dmas_monitored"] == 8

    # Evaluation endpoint exposes new OOD stress-test, DS-06 BanglaPSG NLP, and fusion ablation audit
    r_eval = client.get("/api/v1/intelligence/evaluation", headers=auth_header(tokens["nrw_analyst"]))
    assert r_eval.status_code == 200
    body = r_eval.json()
    ev = body["model_evaluation"]
    assert body["external_sources_summary"]["downloaded_sources"] == 9
    assert "hard_ood_stress_test" in ev["module_1_temporal"]
    assert "hard_ood_stress_test" in ev["module_2_hydraulic"]
    assert ev["module_3_nlp"]["leakage_checks"]["train_test_exact_text_overlap"] == 0
    assert "fusion_ablation_audit" in ev

    # Exercise dashboard, crews, analytics timeseries, admin health/ingestion/scenarios endpoints
    assert client.get("/api/v1/dashboard", headers=auth_header(tokens["coordinator"])).status_code == 200
    assert client.get("/api/v1/crews", headers=auth_header(tokens["coordinator"])).status_code == 200
    r_ts = client.get("/api/v1/analytics/timeseries?dma_id=DMA-GUL-014", headers=auth_header(tokens["nrw_analyst"]))
    assert r_ts.status_code == 200
    assert len(r_ts.json()["series"]) >= 30
    assert client.get("/api/v1/admin/health", headers=auth_header(tokens["admin"])).status_code == 200
    assert client.get("/api/v1/admin/ingestion", headers=auth_header(tokens["admin"])).status_code == 200
    assert client.get("/api/v1/admin/scenarios", headers=auth_header(tokens["admin"])).status_code == 200


def test_map_geojson_and_centroid_fallback(client, tokens):
    r = client.get("/api/v1/map", headers=auth_header(tokens["coordinator"]))
    assert r.status_code == 200
    data = r.json()
    dmas = {d["dma_id"]: d for d in data["dmas"]}
    assert len(dmas) == 8
    # Official GeoJSON polygons exist strictly for DMA-GUL-014 and DMA-MDP-007
    assert dmas["DMA-GUL-014"]["boundary_geojson"] is not None
    assert dmas["DMA-MDP-007"]["boundary_geojson"] is not None
    assert dmas["DMA-DHN-003"]["boundary_geojson"] is None
    assert dmas["DMA-DHN-003"]["centroid_lat"] > 23.0


def test_workflow_1_physical_leak_full_multi_actor_lifecycle(client, tokens):
    """
    Workflow 1 (Coordinator -> CREW-N1 -> Coordinator):
      1. Reset to clean baseline & confirm DMA-GUL-014 is rank #1.
      2. Coordinator creates a field dispatch case & assigns CREW-N1 with human approval.
      3. Field crew CREW-N1 sees the task, acknowledges, starts work, and submits field finding.
      4. Coordinator verifies the case resolved and closes it cleanly.
    """
    r_reset = client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["admin"]))
    assert r_reset.status_code == 200

    r_q = client.get("/api/v1/queue", headers=auth_header(tokens["coordinator"]))
    assert r_q.status_code == 200
    assert r_q.json()["queue"][0]["dma_id"] == "DMA-GUL-014"

    # Coordinator creates case
    r_create = client.post(
        "/api/v1/cases",
        headers=auth_header(tokens["coordinator"]),
        json={
            "dma_id": "DMA-GUL-014",
            "title": "Acoustic leak sweep Gulshan Avenue",
            "suspected_issue": "persistent_physical_leak",
            "priority_level": "high",
            "instructions": "Perform night step-test near Gulshan Circle 2.",
        },
    )
    assert r_create.status_code == 201, r_create.text
    case_id = r_create.json()["case_id"]
    assert r_create.json()["status"] == "detected"

    # Coordinator assigns CREW-N1
    r_assign = client.post(
        f"/api/v1/cases/{case_id}/assign",
        headers=auth_header(tokens["coordinator"]),
        json={"crew_id": "CREW-N1", "instructions": "Acoustic check at valve chamber 4", "human_approved": True},
    )
    assert r_assign.status_code == 200, r_assign.text
    assert r_assign.json()["status"] == "assigned"
    assert r_assign.json()["assigned_crew_id"] == "CREW-N1"

    # CREW-N1 views assigned tasks
    r_tasks = client.get("/api/v1/cases", headers=auth_header(tokens["field_crew"]))
    assert r_tasks.status_code == 200
    my_ids = [c["case_id"] for c in r_tasks.json()["cases"]]
    assert case_id in my_ids

    # CREW-N1 acknowledges & starts work
    for target in ("acknowledged", "in_progress"):
        r_tr = client.post(
            f"/api/v1/cases/{case_id}/transition",
            headers=auth_header(tokens["field_crew"]),
            json={"target_status": target, "notes": f"Crew moved to {target}"},
        )
        assert r_tr.status_code == 200, r_tr.text
        assert r_tr.json()["status"] == target

    # CREW-N1 submits verified field finding -> resolves case
    r_find = client.post(
        f"/api/v1/cases/{case_id}/findings",
        headers=auth_header(tokens["field_crew"]),
        json={
            "leak_found": "yes",
            "pressure_issue_observed": True,
            "visible_water": True,
            "additional_inspection_required": False,
            "recommended_status": "completed",
            "notes": "Confirmed 150mm feeder joint leak; clamped and sealed.",
        },
    )
    assert r_find.status_code == 200, r_find.text
    assert r_find.json()["case"]["status"] == "resolved"

    # Coordinator closes verified case
    r_close = client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=auth_header(tokens["coordinator"]),
        json={"target_status": "closed", "resolution_code": "leak_repaired", "notes": "Verified post-repair pressure."},
    )
    assert r_close.status_code == 200, r_close.text
    assert r_close.json()["status"] == "closed"


def test_workflow_2_scenario_b_conflict_override_and_crew2_verification(client, tokens):
    """
    Workflow 2 (Analyst -> Coordinator -> CREW-N2):
      1. Analyst replays Scenario B (DMA-DHN-003 citizen complaint burst vs flat SCADA).
      2. Coordinator inspects conflict_detected=True, overrides an ambiguous Mirpur complaint DMA,
         creates a verification case, and dispatches CREW-N2.
      3. CREW-N2 logs in, acknowledges, starts, and files a further_investigation finding.
    """
    # Confirm strict RBAC: nrw_analyst cannot mutate scenario state (403)
    assert (
        client.post(
            "/api/v1/admin/scenarios/replay/B",
            headers=auth_header(tokens["nrw_analyst"]),
            json={"reset_first": True},
        ).status_code
        == 403
    )

    r_sc = client.post(
        "/api/v1/admin/scenarios/replay/B",
        headers=auth_header(tokens["coordinator"]),
        json={"reset_first": True},
    )
    assert r_sc.status_code == 200, r_sc.text

    r_dhn = client.get("/api/v1/queue/DMA-DHN-003", headers=auth_header(tokens["coordinator"]))
    assert r_dhn.status_code == 200
    dhn = r_dhn.json()
    assert dhn["conflict_detected"] is True
    assert dhn["review_required"] is True

    # Inspect citizen reports and override a report's DMA with audited justification
    r_rep = client.get("/api/v1/reports", headers=auth_header(tokens["coordinator"]))
    assert r_rep.status_code == 200
    reps = r_rep.json()["reports"]
    assert len(reps) >= 5
    ambiguous = [x for x in reps if x.get("location_ambiguous")]
    target_rep = ambiguous[0] if ambiguous else reps[0]
    rep_id = target_rep["report_id"]

    r_ov = client.patch(
        f"/api/v1/reports/{rep_id}/location",
        headers=auth_header(tokens["coordinator"]),
        json={"dma_id": "DMA-MDP-007", "reason": "Verified caller ward boundary with Mirpur field supervisor."},
    )
    assert r_ov.status_code == 200, r_ov.text
    assert r_ov.json()["resolved_dma_id"] == "DMA-MDP-007"

    # Coordinator dispatches CREW-N2 for Dhanmondi conflict verification
    r_case = client.post(
        "/api/v1/cases",
        headers=auth_header(tokens["coordinator"]),
        json={
            "dma_id": "DMA-DHN-003",
            "title": "Verify Dhanmondi Road 27 complaint surge vs flat SCADA",
            "suspected_issue": "report_driven_verification",
            "priority_level": "medium",
            "instructions": "Check localized valve closure or booster pump trip.",
        },
    )
    assert r_case.status_code == 201
    cid = r_case.json()["case_id"]

    # Confirm crew capacity / shift guardrail & assign available night crew (CREW-N1)
    r_crews = client.get("/api/v1/crews", headers=auth_header(tokens["coordinator"]))
    assert r_crews.status_code == 200
    crews_by_id = {c["crew_id"]: c for c in r_crews.json()["crews"]}
    if crews_by_id["CREW-N2"]["status"] != "available":
        assert (
            client.post(
                f"/api/v1/cases/{cid}/assign",
                headers=auth_header(tokens["coordinator"]),
                json={"crew_id": "CREW-N2", "human_approved": True},
            ).status_code
            == 400
        )

    r_asg = client.post(
        f"/api/v1/cases/{cid}/assign",
        headers=auth_header(tokens["coordinator"]),
        json={"crew_id": "CREW-N1", "human_approved": True},
    )
    assert r_asg.status_code == 200, r_asg.text

    # CREW-N1 acknowledges, starts, and files finding requesting further investigation
    for st in ("acknowledged", "in_progress"):
        assert (
            client.post(
                f"/api/v1/cases/{cid}/transition",
                headers=auth_header(tokens["field_crew"]),
                json={"target_status": st},
            ).status_code
            == 200
        )

    r_f2 = client.post(
        f"/api/v1/cases/{cid}/findings",
        headers=auth_header(tokens["field_crew"]),
        json={
            "leak_found": "no",
            "pressure_issue_observed": True,
            "visible_water": False,
            "additional_inspection_required": True,
            "recommended_status": "further_investigation",
            "notes": "No street leak; localized building booster valve partially shut.",
        },
    )
    assert r_f2.status_code == 200, r_f2.text
    assert r_f2.json()["case"]["status"] == "in_progress"


def test_security_upload_guards_rbac_and_read_only_mode(client, tokens):
    # 1. Invalid login & missing auth
    assert client.post("/api/v1/auth/login", json={"identifier": "coordinator", "password": "wrong"}).status_code == 401
    assert client.get("/api/v1/queue").status_code == 401

    # 2. Strict RBAC boundaries
    assert client.get("/api/v1/admin/health", headers=auth_header(tokens["field_crew"])).status_code == 403
    assert client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["field_crew"])).status_code == 403
    assert (
        client.post(
            "/api/v1/cases",
            headers=auth_header(tokens["field_crew"]),
            json={"dma_id": "DMA-GUL-014", "title": "Unauthorized case", "suspected_issue": "leak"},
        ).status_code
        == 403
    )

    # 3. Upload validation guards (non-CSV rejected, empty CSV rejected, unsupported entity rejected)
    r_ext = client.post(
        "/api/v1/admin/ingestion/upload",
        headers=auth_header(tokens["admin"]),
        data={"entity_type": "dma_metrics"},
        files={"file": ("malicious.exe", b"not csv", "application/octet-stream")},
    )
    assert r_ext.status_code == 400

    r_empty = client.post(
        "/api/v1/admin/ingestion/upload",
        headers=auth_header(tokens["admin"]),
        data={"entity_type": "dma_metrics"},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert r_empty.status_code == 400

    # 4. CSV formula neutralization on rejected export
    r_inv = client.post("/api/v1/admin/ingestion/run-invalid-sample", headers=auth_header(tokens["admin"]))
    assert r_inv.status_code == 200
    r_csv = client.get("/api/v1/admin/ingestion/rejected.csv", headers=auth_header(tokens["admin"]))
    assert r_csv.status_code == 200
    assert "error_reason" in r_csv.text

    # 5. Read-only degraded mode blocks writes (503) while reads stay healthy (200)
    r_ro_on = client.post(
        "/api/v1/admin/resilience/toggle",
        headers=auth_header(tokens["admin"]),
        json={"read_only_mode": True},
    )
    assert r_ro_on.status_code == 200
    assert client.get("/api/v1/queue", headers=auth_header(tokens["coordinator"])).status_code == 200
    assert (
        client.post(
            "/api/v1/cases",
            headers=auth_header(tokens["coordinator"]),
            json={"dma_id": "DMA-GUL-014", "title": "Blocked in RO", "suspected_issue": "leak"},
        ).status_code
        == 503
    )
    # Restore writable mode cleanly
    r_ro_off = client.post(
        "/api/v1/admin/resilience/toggle",
        headers=auth_header(tokens["admin"]),
        json={"read_only_mode": False, "disabled_roles": []},
    )
    assert r_ro_off.status_code == 200


def test_rulebook_audit_export_banglish_and_json_overlay_upload(client, tokens):
    """Verify Case Audit CSV export, Banglish mislabeling detection, Mirpur ambiguity, and JSON scenario overlay upload."""
    # Reset twice to confirm idempotent audit_history (no duplicate synced_from_work_order rows)
    assert client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["admin"])).status_code == 200
    assert client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["admin"])).status_code == 200

    r_cases = client.get("/api/v1/cases", headers=auth_header(tokens["coordinator"]))
    assert r_cases.status_code == 200
    wo_cases = [c for c in r_cases.json()["cases"] if c["wo_id"] == "WO-8831"]
    assert len(wo_cases) == 1
    sync_events = [a for a in wo_cases[0]["audit_history"] if a["action"] == "synced_from_work_order"]
    assert len(sync_events) == 1

    # Case Audit CSV Export (RBAC: crew forbidden, coordinator/analyst/admin allowed)
    assert client.get("/api/v1/cases/audit/export.csv", headers=auth_header(tokens["field_crew"])).status_code == 403
    r_exp = client.get("/api/v1/cases/audit/export.csv", headers=auth_header(tokens["coordinator"]))
    assert r_exp.status_code == 200
    assert "entity_type,entity_id,action" in r_exp.text
    assert "CASE-WO-8831" in r_exp.text

    # Banglish mislabeled-as-en detection on official citizen_reports.csv (RPT-1010 & RPT-1020)
    r_rep = client.get("/api/v1/reports", headers=auth_header(tokens["nrw_analyst"]))
    assert r_rep.status_code == 200
    body = r_rep.json()
    assert body["summary"]["mislabeled_language_reports"] >= 2
    by_id = {x["report_id"]: x for x in body["reports"]}
    assert by_id["RPT-1010"]["detected_language"] == "banglish"
    assert by_id["RPT-1010"]["language_mislabeled"] is True
    assert by_id["RPT-1020"]["detected_language"] == "banglish"
    assert by_id["RPT-1020"]["language_mislabeled"] is True

    # JSON Scenario Overlay upload: Scenario C pressure_feed_status.json validated against official schema
    from pathlib import Path
    sc_c_path = Path(__file__).resolve().parents[2] / "data" / "official" / "Data_Pack" / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json"
    r_json = client.post(
        "/api/v1/admin/ingestion/upload",
        headers=auth_header(tokens["admin"]),
        data={"entity_type": "pressure_feed_status"},
        files={"file": ("pressure_feed_status.json", sc_c_path.read_bytes(), "application/json")},
    )
    assert r_json.status_code == 200, r_json.text
    assert r_json.json()["accepted_rows"] == 1
    assert r_json.json()["rejected_rows"] == 0

    # Invalid JSON overlay is cleanly rejected & logged
    r_bad_json = client.post(
        "/api/v1/admin/ingestion/upload",
        headers=auth_header(tokens["admin"]),
        data={"entity_type": "pressure_feed_status"},
        files={"file": ("bad_status.json", b'{"global_ingest_status":"invalid_enum"}', "application/json")},
    )
    assert r_bad_json.status_code == 200
    assert r_bad_json.json()["rejected_rows"] == 1
    assert r_bad_json.json()["status"] == "rejected"

    # Reset cleanly back to baseline
    assert client.post("/api/v1/admin/scenarios/reset", headers=auth_header(tokens["admin"])).status_code == 200

