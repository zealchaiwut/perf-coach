"""#2278: strength / plyo templates carry a slot tag and drafts pick templates by tag."""
from datetime import date

from backend.models import WorkoutTemplate
from backend.services import template_slots
from backend.services.week_draft import draft_week

WS = date(2026, 12, 21)


def _tagged(name_a="My lower", name_b="My upper", name_l="My light", name_p="My plyo"):
    def sec(ex):
        return [{"type": "straight", "params": {}, "exercises": [{"name": ex, "sets": [{"reps": 5}]}]}]
    mk = lambda n, ex, tss, mins=40: {"name": n, "target_tss": tss, "duration_minutes": mins, "sections": sec(ex)}
    return {"strength_a": mk(name_a, "Front squat", 31), "strength_b": mk(name_b, "Bench", 26),
            "strength_light": mk(name_l, "Lunge", 12, 25), "plyo_p1": mk(name_p, "Box jump", 14, 20)}


def _names(specs, typ):
    return [s["name"] for s in specs if s["session_type"] == typ]


def test_drafts_pick_templates_by_tag():
    specs = draft_week(WS, phase="build", training_tss=300, tagged_templates=_tagged())
    names = _names(specs, "strength")
    assert names and set(names) <= {"My lower", "My upper"}
    assert names[0] == "My lower"
    if len(names) > 1:
        assert names[1] == "My upper"  # A/B alternate in build
    assert _names(specs, "plyo") == ["My plyo"]


def test_taper_picks_light_tag():
    specs = draft_week(WS, phase="taper", training_tss=200, tagged_templates=_tagged())
    names = _names(specs, "strength")
    assert names and set(names) == {"My light"}


def test_changing_template_changes_next_draft():
    a = draft_week(WS, phase="build", training_tss=300, tagged_templates=_tagged(name_a="Old lower"))
    b = draft_week(WS, phase="build", training_tss=300, tagged_templates=_tagged(name_a="New lower"))
    assert "Old lower" in _names(a, "strength") and "New lower" in _names(b, "strength")
    ex = lambda specs: [e["name"] for s in specs if s["session_type"] == "strength"
                        for sec in s["structure"]["sections"] for e in sec["exercises"]]
    assert "Front squat" in ex(b)


def test_untagged_keeps_builtin_fallback():
    specs = draft_week(WS, phase="build", training_tss=300)
    assert "Strength A · lower" in _names(specs, "strength")


def test_tag_validation():
    assert template_slots.valid_tag(None) and template_slots.valid_tag("plyo_p4")
    assert not template_slots.valid_tag("strength_c")
    assert "slot_tag" in WorkoutTemplate.__table__.c


def test_template_spec_from_legacy_exercises():
    class T:
        id = "x"; name = "Legacy"; session_v2 = None; tss_estimate = 22.0
        exercises = [{"name": "Squat", "sets": 3, "reps": 5, "rpe": 8}]
    spec = template_slots.template_spec(T())
    assert spec["target_tss"] == 22.0
    assert len(spec["sections"][0]["exercises"][0]["sets"]) == 3
