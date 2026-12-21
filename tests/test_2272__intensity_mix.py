"""#2272 AC: per-phase Z1/Z2/Z3 table, zone mapping, post-sizing adjustment, week payload intensity."""
from datetime import date

import pytest

from backend.services import intensity_mix as im
from backend.services.week_draft import draft_week

WS = date(2027, 1, 18)  # 18-24 Jan 2027, mid build


@pytest.mark.parametrize("phase,stage,exp", [
    ("build", "early", (85, 10, 5)), ("build", "mid", (80, 12, 8)), ("build", "late", (78, 17, 5)),
    ("peak", None, (78, 17, 5)), ("taper", None, (80, 12, 8)), ("easier", None, (92, 6, 2)),
    ("recovery", None, (92, 6, 2)),
])
def test_target_table_by_phase(phase, stage, exp):
    t = im.target_for(phase, stage)
    assert (t["z1"], t["z2"], t["z3"]) == exp


def test_polarized_peak_for_short_goal():
    t = im.target_for("peak", None, goal_km=10)
    assert t["z2"] == 7 and t["z3"] == 15
    assert im.target_for("peak", None, goal_km=42.2)["z2"] == 17


def test_zone_mapping():
    assert im.run_zone_minutes(60, "easy") == {"z1": 60.0, "z2": 0.0, "z3": 0.0}
    tempo = im.run_zone_minutes(60, "tempo")
    assert tempo["z2"] > 0 and tempo["z3"] == 0
    assert im.run_zone_minutes(60, "interval")["z3"] > 0


def test_payload_ok_flag():
    t = {"z1": 80, "z2": 12, "z3": 8}
    assert im.intensity_payload([(100, "easy", None)], t)["ok"] is False
    p = im.intensity_payload([(80, "easy", None), (12, "tempo", [[0, 0.7], [1, 0.95]]),
                              (8, "interval", [[0, 0.7], [1, 1.2]])], t)
    assert p["ok"] is True and p["target"] == t


@pytest.mark.parametrize("phase,stage,tss", [("build", "early", 300), ("build", "mid", 329), ("build", "late", 400),
                                             ("peak", None, 350), ("taper", None, 200), ("easier", None, 220)])
def test_drafted_week_within_tolerance(phase, stage, tss):
    notes = []
    sp = draft_week(WS, phase=phase, stage=stage, training_tss=tss, threshold_pace=360, notes_out=notes)
    t = im.target_for(phase, stage)
    zm = im.zone_minutes(im._runs_of(sp))
    assert not im.over_target(zm, t) or any("still above target" in n for n in notes), (im._pcts(zm), t, notes)


def test_adjust_shortens_quality_then_lengthens_easy():
    sp = draft_week(WS, phase="build", stage="mid", training_tss=329, threshold_pace=360, notes_out=[])
    tight = {"z1": 92, "z2": 6, "z3": 2}
    notes = im.adjust_week(sp, tight, 360)
    assert any("Quality shortened" in n for n in notes)
    assert all(s["structure"]["reps"] >= im.MIN_REPS for s in sp if s["structure"].get("slot") in ("threshold", "intervals", "race_pace") and s["structure"].get("ladder_step"))
