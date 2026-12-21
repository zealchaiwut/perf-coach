"""#2270 S-2: slot catalog acceptance tests (no DB, no HTTP)."""
import pytest

from backend.services import slot_catalog as sc
from backend.services.session_sections import build_session_v2, mirror_structure

NINE = ["easy", "long", "threshold", "intervals", "race_pace", "strength", "plyo", "race", "rest"]


def test_nine_slots():
    assert sorted(sc.SLOTS) == sorted(NINE)


@pytest.mark.parametrize("slot", NINE)
def test_every_slot_has_its_rules(slot):
    g = sc.get_slot(slot)
    for k in sc.SLOT_KEYS:
        assert k in g, k
    assert g["variants"] and isinstance(g["hard_day"], bool)
    assert g["duration_min"] <= g["duration_max"]
    assert g["phases"] and set(g["phases"]) <= set(sc.PHASES)
    assert isinstance(g["can_share_day"], bool)


def test_variants_and_hard_flags():
    assert sc.SLOTS["easy"]["variants"] == ("recovery", "easy", "easy_strides")
    assert len(sc.SLOTS["strength"]["variants"]) == 3
    assert [sc.is_hard_day(s) for s in ("easy", "strength", "plyo")] == [False] * 3
    for s in ("long", "threshold", "intervals", "race"):
        assert sc.is_hard_day(s)
    assert not sc.is_hard_day("race_pace", "taper_sharpener")
    assert sc.is_hard_day("race_pace", "goal_pace_blocks")


def test_plyo_never_before_quality_and_p4_rule():
    for q in ("threshold", "intervals", "race_pace"):
        assert not sc.can_precede("plyo", q)
    assert sc.can_precede("plyo", "easy")
    p4 = sc.get_step("P4")
    assert p4["never_taper"] and "taper" not in p4["phases"]
    assert not sc.slot_allowed_in_phase("plyo", "taper")


def test_ladder_lengths_and_ids():
    assert [s["id"] for s in sc.ladder("threshold")] == [f"T{i}" for i in range(1, 8)]
    assert [s["id"] for s in sc.ladder("intervals")] == [f"I{i}" for i in range(1, 7)]
    assert [s["id"] for s in sc.ladder("race_pace")] == ["R1", "R2", "R3", "R4", "RS"]
    assert [s["id"] for s in sc.ladder("plyo")] == ["P1", "P2", "P3", "P4"]


@pytest.mark.parametrize("slot", list(sc.LADDERS))
def test_every_ladder_step_has_its_fields(slot):
    for st in sc.LADDERS[slot]:
        for k in ("reps", "work", "work_unit", "recovery", "warmup_min", "cooldown_min", "zone"):
            assert st.get(k) is not None, (st["id"], k)
        assert st["reps"] > 0 and st["work"] > 0 and st["recovery"] >= 0
        assert st["zone"] in sc.ZONES


def test_spec_ladder_values():
    t = {s["id"]: (s["reps"], s["work"]) for s in sc.ladder("threshold")}
    assert t == {"T1": (1, 20), "T2": (2, 12), "T3": (2, 15), "T4": (5, 6),
                 "T5": (4, 8), "T6": (3, 10), "T7": (2, 20)}
    i = {s["id"]: (s["reps"], s["work"]) for s in sc.ladder("intervals")}
    assert i == {"I1": (8, 60), "I2": (6, 800), "I3": (5, 1000), "I4": (4, 1200),
                 "I5": (5, 1200), "I6": (3, 1600)}
    assert sc.get_step("I1")["alt_work"] == 400
    r = {s["id"]: (s["reps"], s["work"]) for s in sc.ladder("race_pace")}
    assert r == {"R1": (2, 15), "R2": (3, 15), "R3": (2, 25), "R4": (1, 40), "RS": (4, 1000)}


def test_long_rules():
    assert sc.max_long_minutes(100) == pytest.approx(110)
    assert sc.max_long_minutes(140) == 150  # +10% would be 154, capped
    assert sc.max_long_minutes(145) == 150
    assert sc.LONG_RULES["long_race_pace"]["longest_weeks_out"] == 3
    assert sc.LONG_RULES["long_race_pace"]["longest_min"] == (150, 165)


def test_session_v2_carries_slot_fields_and_mirror():
    meta = sc.session_meta("threshold", "tempo", "T2", "Second step after T1 went well")
    v2 = build_session_v2("run", "Threshold", None, None, slot_meta=meta)
    for k, v in meta.items():
        assert v2[k] == v
    st = mirror_structure(v2, {"run_subtype": "threshold"})
    assert st["slot"] == "threshold" and st["ladder_step"] == "T2" and st["run_subtype"] == "threshold"


def test_session_v2_without_meta_unchanged():
    v2 = build_session_v2("run", "Easy", None, None)
    assert "slot" not in v2
