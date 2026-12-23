"""#2330 Changing a session's type changes the whole session; duration is the sum of its sections."""
import copy
import uuid
from datetime import date

import pytest

from backend.services import session_type as stp
from backend.services.session_schema import validate_session

TH = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}


def tempo_t1(minutes_main=20, name="20 min tempo", duration=45):
    return {"schema_version": 2, "kind": "run", "slot": "threshold", "variant": "tempo",
            "ladder_step": "T1", "why": "T1 20 min tempo", "target_rpe": 6, "duration_minutes": duration,
            "sections": [
                {"type": "warmup", "kind": "warmup", "name": "Warm-up", "zone": "easy", "params": {"minutes": 10}},
                {"type": "run_main", "kind": "main", "name": "Tempo", "zone": "tempo", "params": {"minutes": minutes_main}},
                {"type": "cooldown", "kind": "cooldown", "name": "Cool-down", "zone": "easy", "params": {"minutes": 10}}]}


STATE = {"threshold": {"step": "T1"}}


def with_main(v2, minutes, zone):
    v2 = copy.deepcopy(v2)
    v2["sections"][0]["params"]["minutes"] = 10
    v2["sections"][1]["zone"] = zone
    v2["sections"][1]["params"]["minutes"] = minutes
    return v2


# AC 1a: tempo to easy by type
def test_tempo_to_easy_by_type():
    out = stp.apply_save(tempo_t1(), "20 min tempo", new_type="easy", ladder_state=STATE)
    v2 = out["session_v2"]
    assert (v2["slot"], v2["variant"]) == ("easy", "easy")
    assert not v2.get("ladder_step")
    assert v2["target_rpe"] == 3
    assert out["changed_from"] == "Tempo T1"
    assert out["name"].startswith("Easy")
    assert "T1" not in (v2.get("why") or "")
    assert stp.label(v2) == "Easy"
    assert not validate_session(v2)
    # duration is the sum of sections, not the stored 45
    assert v2["duration_minutes"] == sum(s["params"]["minutes"] for s in v2["sections"])
    assert out["ladder_state"] == STATE  # the ladder's stored step never moves


# AC 1b: tempo to easy by editing only the sections (Wed 23 Dec: 10 + 40 + 10)
def test_tempo_to_easy_by_sections_only():
    edited = with_main(tempo_t1(), 40, "easy")
    out = stp.apply_save(edited, "20 min tempo", new_type=None, old_v2=tempo_t1(), ladder_state=STATE)
    v2 = out["session_v2"]
    assert (v2["slot"], v2["variant"]) == ("easy", "easy")
    assert not v2.get("ladder_step")
    assert v2["duration_minutes"] == 60
    assert out["changed_from"] == "Tempo T1"
    assert out["name"] != "20 min tempo"
    assert v2["target_rpe"] == 3
    assert out["ladder_state"] == STATE


def test_sections_still_fit_keeps_slot_and_step():
    edited = with_main(tempo_t1(), 25, "tempo")
    out = stp.apply_save(edited, "20 min tempo", old_v2=tempo_t1(), ladder_state=STATE)
    v2 = out["session_v2"]
    assert (v2["slot"], v2["ladder_step"]) == ("threshold", "T1")
    assert v2["duration_minutes"] == 45
    assert out["changed_from"] is None


# AC 1c: easy to intervals
def easy_session():
    return {"schema_version": 2, "kind": "run", "slot": "easy", "variant": "easy", "target_rpe": 3,
            "duration_minutes": 40, "why": "Easy aerobic volume between hard days",
            "sections": [{"type": "run_main", "kind": "main", "name": "Easy", "zone": "easy",
                          "params": {"minutes": 40}}]}


def test_easy_to_intervals_without_matching_step_has_no_step():
    out = stp.apply_save(easy_session(), "Easy 40 min", new_type="intervals", ladder_state={"intervals": {"step": "I3"}})
    v2 = out["session_v2"]
    assert (v2["slot"], v2["variant"]) == ("intervals", "vo2_reps")
    assert not v2.get("ladder_step")  # work does not match I3
    assert v2["target_rpe"] == 8
    assert out["changed_from"] == "Easy"
    assert out["ladder_state"]["intervals"]["step"] == "I3"


def test_easy_to_threshold_takes_users_step_when_work_matches():
    v2 = easy_session()
    v2["sections"] = [
        {"type": "warmup", "kind": "warmup", "name": "Warm-up", "zone": "easy", "params": {"minutes": 10}},
        {"type": "run_main", "kind": "main", "name": "Main", "zone": "tempo", "params": {"minutes": 20}},
        {"type": "cooldown", "kind": "cooldown", "name": "Cool-down", "zone": "easy", "params": {"minutes": 10}}]
    out = stp.apply_save(v2, "Easy 40 min", new_type="tempo", old_v2=easy_session(), ladder_state=STATE)
    assert out["session_v2"]["ladder_step"] == "T1"
    assert out["session_v2"]["slot"] == "threshold"


# AC 1d: a custom name is kept
@pytest.mark.parametrize("how", ["type", "sections"])
def test_custom_name_kept(how):
    custom = "Shakeout with Sam"
    if how == "type":
        out = stp.apply_save(tempo_t1(), custom, new_type="easy", ladder_state=STATE)
    else:
        out = stp.apply_save(with_main(tempo_t1(), 40, "easy"), custom, old_v2=tempo_t1(), ladder_state=STATE)
    assert out["name"] == custom
    assert out["session_v2"]["slot"] == "easy"
    assert out["ladder_state"] == STATE


# AC 1e: the ladder step stays unchanged in each case (checked above); duration owner
def test_strength_uses_section_minutes_and_keeps_stored_without():
    s = {"schema_version": 2, "kind": "strength", "duration_minutes": 45, "sections": [
        {"type": "warmup", "name": "Warm-up", "params": {"minutes": 6}, "exercises": []},
        {"type": "straight", "name": "Main", "params": {"minutes": 30}, "exercises": []}]}
    assert stp.derived_minutes(s) == 36
    s2 = {"schema_version": 2, "kind": "strength", "duration_minutes": 45,
          "sections": [{"type": "straight", "name": "Main", "params": {}, "exercises": []}]}
    assert stp.derived_minutes(s2) == 45


def test_read_never_returns_stale_duration():
    stale = tempo_t1(minutes_main=40, duration=45)
    assert stp.synced(stale)["duration_minutes"] == 60


def test_leaving_ladder_clears_changed_from_when_done():
    out = stp.apply_save(tempo_t1(), "x", new_type="easy", ladder_state=STATE)
    assert stp.visible_changed_from(out["session_v2"], done=False) == "Tempo T1"
    assert stp.visible_changed_from(out["session_v2"], done=True) is None


# repair
def test_repair_is_idempotent_and_skips_done():
    from scripts import repair_session_types as rep
    stale = with_main(tempo_t1(), 40, "easy")
    fixed, changed = rep.repair_one(stale, "20 min tempo")
    assert changed and fixed["session_v2"]["slot"] == "easy" and fixed["session_v2"]["duration_minutes"] == 60
    again, changed2 = rep.repair_one(fixed["session_v2"], fixed["name"])
    assert not changed2
