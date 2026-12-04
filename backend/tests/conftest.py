"""Shared pytest fixtures for HydroCommand backend test suite."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if os.getenv("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    _TEST_DB = Path(tempfile.gettempdir()) / "hydrocommand_pytest.db"
    if _TEST_DB.exists():
        _TEST_DB.unlink()
    os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def tokens(client):
    out = {}
    for role in ["coordinator", "field_crew", "nrw_analyst", "admin"]:
        r = client.post(f"/api/v1/auth/demo/{role}")
        assert r.status_code == 200
        out[role] = r.json()["access_token"]
    # Also test real password login for second field crew (CREW-N2)
    r2 = client.post(
        "/api/v1/auth/login",
        json={"identifier": "crew_night_2", "password": "demo-crew2-2026"},
    )
    assert r2.status_code == 200, r2.text
    out["field_crew_2"] = r2.json()["access_token"]
    return out


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
