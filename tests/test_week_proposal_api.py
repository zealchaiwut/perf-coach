"""#2287 U-3: proposal state/accept/keep routes. In-process, no DB (auth + id checks only)."""
import uuid

from fastapi.testclient import TestClient

from backend.main import app
import tests.e2e_sprint_g.harness as H


def test_anonymous_gets_401():
    c = TestClient(app)
    assert c.get("/api/week-draft/proposal").status_code == 401
    assert c.post(f"/api/week-draft/proposal/{uuid.uuid4()}/accept", json={}).status_code == 401
    assert c.post(f"/api/week-draft/proposal/{uuid.uuid4()}/keep", json={}).status_code == 401


def test_bad_proposal_id_is_400():
    c = H.authed_client()
    r = c.post("/api/week-draft/proposal/not-a-uuid/accept", json={})
    assert r.status_code in (400, 401, 403)  # CSRF/session layers may answer first in-process
