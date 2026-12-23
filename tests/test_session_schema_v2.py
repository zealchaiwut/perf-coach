"""#2097 — schema_version 2 session JSON: validation, section types, round trip."""
import json
from pathlib import Path

import pytest

from backend.services.session_schema import (
    SECTION_TYPES, convert_legacy, format_session, validate_and_derive, validate_session,
)

FIXTURE = Path(__file__).parent / "fixtures" / "strength_editor_session_v2.json"


def _mock():
    return json.loads(FIXTURE.read_text())


def test_strength_editor_mock_validates_and_round_trips_unchanged():
    d = _mock()
    assert validate_session(d) == []
    assert json.loads(format_session(d)) == d
    assert format_session(json.loads(format_session(d))) == format_session(d)


@pytest.mark.parametrize("stype", SECTION_TYPES)
def test_each_section_type_validates(stype):
    params = {"minutes": 5} if stype in ("warmup", "cooldown") else {"rounds": 3, "rest_s": 30}
    if stype == "run_main":
        params = {"minutes": 20, "pace_target": "7:56 /km"}
    sec = {"type": stype, "name": "X", "params": params,
           "exercises": [{"name": "Thing", "sets": [{"reps": 5, "kg": 10}]}]}
    r = validate_and_derive({"kind": "strength", "sections": [sec]})
    assert r["ok"], r


def test_unknown_section_type_error_has_path_and_line():
    d = _mock()
    d["sections"][2]["type"] = "bogus"
    r = validate_and_derive(d)
    assert not r["ok"]
    e = r["errors"][0]
    assert e["path"] == "sections[2].type"
    assert '"type": "bogus"' in format_session(d).splitlines()[e["line"] - 1]


def test_set_needs_reps_or_time_and_rejects_negative_kg():
    d = _mock()
    d["sections"][1]["exercises"][0]["sets"][0] = {"kg": -5}
    paths = {e["path"] for e in validate_and_derive(d)["errors"]}
    assert "sections[1].exercises[0].sets[0]" in paths
    assert "sections[1].exercises[0].sets[0].kg" in paths


def test_logged_values_and_run_summary_allowed():
    d = {"kind": "run", "sections": [{
        "type": "run_main", "name": "Tempo",
        "params": {"minutes": 30, "pace_target": "5:30", "hr_cap": 165},
        "summary": {"elapsed_s": 1800, "distance_km": 5.4, "avg_pace": "5:33",
                    "avg_hr": 158, "avg_power": 290}}]}
    assert validate_and_derive(d)["ok"]
    s = {"sections": [{"type": "straight", "exercises": [{"name": "Squat", "sets": [
        {"reps": 5, "kg": 70, "done_reps": 5, "done_kg": 72.5, "done_at": "2026-12-10T08:00:00Z"}]}]}]}
    assert validate_and_derive(s)["ok"]


def test_duration_and_tss_derived_when_missing_and_kept_when_given():
    r = validate_and_derive(dict(_mock(), kind="strength", target_rpe=7))
    assert r["ok"] and r["duration_minutes"] > 0 and isinstance(r["tss"], int)
    # #2346: a strength session with sets takes its minutes from the sets; a stored target_tss is kept
    r2 = validate_and_derive(dict(_mock(), kind="strength", target_rpe=7,
                                  duration_minutes=60, target_tss=55))
    assert (r2["duration_minutes"], r2["tss"]) == (r["duration_minutes"], 55)
    # a run keeps its stored duration
    r3 = validate_and_derive(dict(_mock(), kind="run", target_rpe=7, duration_minutes=60, target_tss=55))
    assert (r3["duration_minutes"], r3["tss"]) == (60, 55)


def test_invalid_text_and_non_object():
    assert validate_session([]) [0]["path"] == ""
    assert validate_session({"kind": "yoga", "sections": []})[0]["path"] == "kind"


def test_convert_legacy_flat_exercises_with_blocks():
    legacy = {"exercises": [
        {"name": "Squat", "block": "Heavy", "sets": [{"kg": 60, "reps": 5}]},
        {"name": "Row", "block": "Heavy", "sets": 3, "reps": 8, "kg": 30},
        {"name": "Plank", "block": "Core", "sets": [{"hold": "45s"}]},
    ]}
    s = convert_legacy(legacy, kind="strength", notes="n")
    assert s["schema_version"] == 2 and s["notes"] == "n"
    assert [x["name"] for x in s["sections"]] == ["Heavy", "Core"]
    assert len(s["sections"][0]["exercises"][1]["sets"]) == 3
    assert s["sections"][1]["exercises"][0]["sets"] == [{"time_s": 45}]
    assert validate_session(s) == []


def test_convert_notes_only_gives_empty_sections():
    s = convert_legacy(None, kind="strength", notes="felt heavy")
    assert s["sections"] == [] and s["notes"] == "felt heavy"
    assert validate_session(s) == []


def test_convert_run_blocks():
    s = convert_legacy({"blocks": [{"name": "Warm-up", "duration_minutes": 10},
                                   {"name": "Tempo", "duration_minutes": 20, "pace": "5:30"}]}, kind="run")
    assert [x["type"] for x in s["sections"]] == ["warmup", "run_main"]
    assert validate_session(s) == []


def test_validate_endpoint(as_user):
    from fastapi.testclient import TestClient
    import uuid
    from backend.main import app
    as_user(uuid.uuid4())
    c = TestClient(app)
    r = c.post("/api/sessions/validate", json={"session": _mock()})
    assert r.status_code == 200 and r.json()["ok"] is True
    bad = _mock(); bad["sections"][0]["type"] = "nope"
    j = c.post("/api/sessions/validate", json={"session": bad}).json()
    assert j["ok"] is False and j["errors"][0]["path"] == "sections[0].type" and j["errors"][0]["line"]
    assert c.post("/api/sessions/validate", json={}).status_code == 422
