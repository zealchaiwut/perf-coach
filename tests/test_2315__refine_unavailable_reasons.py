"""#2315 each unavailable reason shows correctly: pure reason logic, the API shape, and the drawer wiring."""
import pytest

from backend.services import refine_session as rs

ON = {"ai_refine_enabled": True}


def test_each_reason():
    assert rs.reason_for(ON, llm_on=False, global_on=True, used=0) == "server_off"
    assert rs.reason_for(ON, llm_on=True, global_on=False, used=0) == "kill_switch"
    assert rs.reason_for({"ai_refine_enabled": False}, llm_on=True, global_on=True, used=0) == "user_off"
    assert rs.reason_for(ON, llm_on=True, global_on=True, used=4) == "limit"
    assert rs.reason_for(ON, llm_on=True, global_on=True, used=3) is None


@pytest.mark.parametrize("reason,text,href", [
    ("user_off", "Plan settings › Advanced", "/v2/performance?tab=season&settings=1"),
    ("server_off", "off on this server", "/settings"),
    ("kill_switch", "Switched off by admin", "/admin/ai-refinement"),
    ("limit", "Limit reached", "/v2/performance"),
])
def test_message_and_link(reason, text, href):
    d = rs.availability_dict(reason, 4)
    assert d["available"] is False and text in d["message"] and d["href"].startswith(href)


def test_available_has_no_reason():
    d = rs.availability_dict(None, 1)
    assert d["available"] and d["message"] is None


def test_first_failing_reason_wins():
    assert rs.reason_for({}, llm_on=False, global_on=False, used=9) == "server_off"


def test_anonymous_gets_401():
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    assert c.get("/api/session-refine/availability").status_code == 401
    assert c.post("/api/session-refine/abc", json={}).status_code == 401


def test_drawer_shows_reason_instead_of_hiding():
    js = open("frontend/js/session-refine.js").read()
    for needle in ("data-sr-reason", "a.message", "a.href", "Refine with AI", "Allow moving it", "data-sr-accept", "data-sr-keep"):
        assert needle in js
    assert "session-refine.js" in open("frontend/pages/v2-training-plan.html").read()
    assert "SessionRefine" in open("frontend/js/v2-session-drawer.js").read()
