"""#2280 Plan settings Advanced: every control round-trips through the API."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import week_draft
from backend.services.v3_load_plan import merge_v3_settings

client = TestClient(app)


def test_defaults_carry_new_keys():
    d = merge_v3_settings(None)
    assert d["min_run_days"] == 4 and d["quality_types"] is None
    assert d["gym_after_run_days"] == [] and d["ai_refine_enabled"] is False and d["ai_read_notes"] is False


def test_anonymous_gets_401():
    assert client.put("/api/plan-settings", json={"min_run_days": 5}).status_code == 401
    assert client.get("/api/plan/ladder-state").status_code == 401


@pytest.fixture
def authed():
    from backend.auth import resolve_user
    from backend.models import User
    import uuid
    u = User(id=uuid.uuid4(), name="t")
    app.dependency_overrides[resolve_user] = lambda: u
    yield u
    app.dependency_overrides.pop(resolve_user, None)


@pytest.mark.parametrize("body,field", [
    ({"min_run_days": 0}, "min_run_days"), ({"min_run_days": 8}, "min_run_days"),
    ({"quality_types": ["sprints"]}, "quality_types"),
    ({"day_roles": ["quality", "quality", "quality", "run", "rest", "run", "long"]}, "day_roles"),
    ({"gym_after_run_days": [7]}, "gym_after_run_days"),
])
def test_validation_422(authed, body, field):
    r = client.put("/api/plan-settings", json=body)
    assert r.status_code == 422 and r.json()["detail"]["field"] == field


def test_two_quality_days_and_gym_after_run_in_draft():
    roles = ["strength", "quality", "run", "quality", "rest", "run", "long"]
    plain = merge_v3_settings({"day_roles": roles})
    dbl = merge_v3_settings({"day_roles": roles, "gym_after_run_days": [1]})
    assert dbl["gym_after_run_days"] == [1] and plain["gym_after_run_days"] == []
    assert week_draft._role_for_day(dbl["day_roles"], 1) == "quality"


def test_frontend_wiring():
    js = open("frontend/js/v3-season.js").read()
    for needle in ("v3-minrun", "data-gym", "gym_after_run_days", "quality_types", "ai_refine_enabled",
                   "ai_read_notes", "/api/plan/ladder-state", "Let the phase decide"):
        assert needle in js
