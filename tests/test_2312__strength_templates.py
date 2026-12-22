"""#2312 X-4: strength from tagged templates, no session literals in week_draft, full prescription in the drawer."""
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services import session_builder as sb
from backend.services.strength_sections import planned_strength_sections
from backend.services.week_draft import draft_week

WS = date(2026, 12, 21)


def _tagged():
    secs = [
        {"type": "warmup", "params": {"minutes": 5}, "exercises": [{"name": "Hip bridge", "sets": [{"reps": 10}]}]},
        {"type": "straight", "params": {"rest_s": 120},
         "exercises": [{"name": "Back squat", "sets": [{"reps": 5, "rpe": 7.5}] * 3}]},
        {"type": "superset", "params": {"rounds": 2}, "exercises": [
            {"name": "Split squat", "sets": [{"reps": 8, "rpe": 7}] * 2},
            {"name": "Calf raise", "sets": [{"reps": 12, "rpe": 7}] * 2}]},
    ]
    return {"strength_a": {"duration_minutes": 50, "target_tss": 30, "sections": secs, "name": "Lower"},
            "strength_b": {"duration_minutes": 40, "target_tss": 25, "name": "Upper", "sections": [
                {"type": "straight", "params": {}, "exercises": [{"name": "Bench", "sets": [{"reps": 6}] * 3}]}]}}


def _week(tagged):
    return draft_week(WS, phase="build", stage="mid", training_tss=300, threshold_pace=360, planned_km=30,
                      tagged_templates=tagged)


def _strength(specs):
    return [s for s in specs if s["session_type"] == "strength"]


def test_no_session_literals_in_week_draft():  # AC1
    src = Path("backend/services/week_draft.py").read_text()
    assert not re.search(r"_STRENGTH_A|_STRENGTH_LIGHT|\b_PLYO\b|Back squat|Pogo hops|Kettlebell", src)


def test_draft_uses_tagged_templates_with_all_sections():  # AC2
    a = next(s for s in _strength(_week(_tagged())) if s["structure"]["variant"] == "A_lower")
    assert [x["type"] for x in a["structure"]["sections"]] == ["warmup", "straight", "superset"]
    assert not a["structure"].get("template_fallback")


def test_layer2_build_keeps_sections_and_hint():
    t = sb.templates_from_tagged(_tagged())
    built = sb.build_strength("A_lower", "build", {"back squat": {"kg": 80, "reps": 5, "rpe": 7}}, t)
    assert [s["type"] for s in built["sections"]] == ["warmup", "straight", "superset"]
    assert built["template_fallback"] is False
    squat = built["sections"][1]["exercises"][0]
    assert len(squat["sets"]) == 3 and squat["sets"][0]["rpe"] == 7.5 and "80" in squat["hint"]


def test_drawer_shows_prescription_rest_and_last_set():  # AC3
    structure = {"sections": [{"type": "straight", "params": {"rest_s": 120}, "exercises": [
        {"name": "Back squat", "hint": "last 80 kg × 5 @ 7", "sets": [{"reps": 5, "rpe": 7.5}] * 3}]}]}
    p = SimpleNamespace(session_v2=structure, structure=structure)
    row = planned_strength_sections(p)[0]["rows"][0]
    assert row["rx"] == "3 × 5 @ RPE 7.5"
    assert row["rest"] == "rest 2:00"
    assert row["hint"] == "last 80 kg × 5 @ 7"
    assert planned_strength_sections(p)[0]["badge"] == "STRAIGHT SETS"


def test_untagged_user_gets_fallback_notice_flag():  # AC4
    a = _strength(_week({}))
    assert a and all(s["structure"]["template_fallback"] for s in a)
    built = sb.build_strength("A_lower", "build", None, None)
    assert built["template_fallback"] is True


def test_drawer_payload_carries_flag_and_notice_text_in_view():
    js = Path("frontend/js/lib/session-drawer-view.js").read_text()
    assert "Using the basic template" in js and "Ask your admin to tag templates" in js
    assert "tag=untagged" in js
