"""Issue #2130 — Estimate block: per-section minutes/TSS from the one estimator."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.session_schema import validate_and_derive

client = TestClient(app)

SESSION = {
    "schema_version": 2, "kind": "strength", "target_rpe": 6,
    "sections": [
        {"type": "warmup", "name": "Warm-up", "params": {"minutes": 6}},
        {"type": "superset", "name": "Superset", "params": {"rounds": 3, "rest_s": 30},
         "exercises": [{"name": "Split squat", "sets": [{"reps": 10}]},
                       {"name": "Row", "sets": [{"reps": 10}]}]},
        {"type": "cooldown", "name": "Cool-down", "params": {"minutes": 5}},
    ],
}


def test_sections_sum_to_total_and_duration():
    r = validate_and_derive(SESSION)
    assert r["ok"] and len(r["sections"]) == 3
    assert [s["name"] for s in r["sections"]] == ["Warm-up", "Superset", "Cool-down"]
    assert sum(s["tss"] for s in r["sections"]) == r["tss"]
    assert sum(s["minutes"] for s in r["sections"]) == r["duration_minutes"]
    assert r["sections"][1]["rounds"] == 3
    assert "RPE" in r["method"]


def test_adding_exercise_changes_section_and_total():
    import copy
    s2 = copy.deepcopy(SESSION)
    s2["sections"][1]["exercises"].append({"name": "Plank", "sets": [{"time_s": 60}]})
    a, b = validate_and_derive(SESSION), validate_and_derive(s2)
    assert b["sections"][1]["tss"] > a["sections"][1]["tss"]
    assert b["tss"] > a["tss"]


def test_target_tss_override_still_adds_up():
    s = dict(SESSION, target_tss=15)
    r = validate_and_derive(s)
    assert r["tss"] == 15 and sum(x["tss"] for x in r["sections"]) == 15


def test_endpoint_returns_sections(as_user):
    import uuid
    as_user(uuid.uuid4())
    r = client.post("/api/sessions/validate", json={"session": SESSION})
    j = r.json()
    assert r.status_code == 200 and j["ok"] and sum(s["tss"] for s in j["sections"]) == j["tss"]


def test_invalid_has_no_sections():
    r = validate_and_derive({"kind": "strength"})
    assert r["ok"] is False and "sections" not in r


def test_editor_js_wires_estimate_block():
    js = Path("frontend/js/v2-session-editor.js").read_text()
    assert "se-estblock" in js and "Estimate" in js and "est.sections" in js
    assert "of ' +" in js or "target" in js
