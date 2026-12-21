"""#2277 T-1: strength by tag and phase, sets x reps @ RPE, no weights, last set as a hint."""
from backend.services import session_builder as sb


def test_ab_alternate_light_in_deload_taper():
    assert [sb.strength_variant("build", i) for i in range(3)] == ["A_lower", "B_upper_core", "A_lower"]
    assert sb.strength_variant("taper", 0) == "light" and sb.strength_variant("easier", 1) == "light"


def _sets(b):
    return b["sections"][0]["exercises"][0]["sets"]


def test_rpe_and_reps_by_phase_no_weights():
    build = sb.build_strength("A_lower", "build")
    assert all(7 <= s["rpe"] <= 8 and 5 <= s["reps"] <= 6 for s in _sets(build))
    peak = sb.build_strength("A_lower", "peak")
    assert all(s["rpe"] == 8 and 3 <= s["reps"] <= 5 for s in _sets(peak))
    for b in (build, peak):
        assert all("kg" not in s for e in b["sections"][0]["exercises"] for s in e["sets"])


def test_deload_has_fewer_sets():
    assert len(_sets(sb.build_strength("A_lower", "easier"))) < len(_sets(sb.build_strength("A_lower", "build")))


def test_last_set_is_a_hint_only():
    b = sb.build_strength("A_lower", "build", {"back squat": {"kg": 60, "reps": 5, "rpe": 7}})
    assert b["hints"]["Back squat"] == "last 60 kg × 5 @ 7"
    assert "kg" not in _sets(b)[0]


def test_machine_exercises_filtered():
    assert not sb._equipment_ok("Leg press") and sb._equipment_ok("Back squat")
