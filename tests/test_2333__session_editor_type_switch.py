"""#2333 Editor type switch: the backend owner returns the whole changed session (pure, no DB)."""
import copy

from backend.services import session_type as stp
from backend.services.session_schema import validate_session
from tests.test_2330__session_type_change import STATE, TH, tempo_t1, with_main

CTX = {"thresholds": TH, "zones": None, "goal_pace": None}


def test_change_to_easy_matches_everything():
    """AC: change to Easy, save, reopen: type, name, zone, RPE and duration all match."""
    v2 = tempo_t1()
    res = stp.change_type(v2, "20 min tempo", "easy", ladder_state=STATE, ctx=CTX)
    out = res["session_v2"]
    assert res["type_key"] == "easy" and res["label"] == "Easy"
    assert res["name"].startswith("Easy")
    assert res["zone"] == "easy" and res["rpe"] == 3 == out["target_rpe"]
    assert out["duration_minutes"] == sum(s["params"]["minutes"] for s in out["sections"]) == 40
    assert "from Tempo T1 to Easy" in res["notice"]
    assert not validate_session(out)
    # reopening the saved session reads back the same type
    assert stp.type_key(out) == "easy" and stp.label(out) == "Easy"
    # a save of that session changes nothing further
    again = stp.apply_save(out, res["name"], old_v2=out, ladder_state=STATE, ctx=CTX)
    assert again["session_v2"]["slot"] == "easy" and again["name"] == res["name"]


def test_input_is_not_mutated_cancel_changes_nothing():
    v2 = tempo_t1()
    before = copy.deepcopy(v2)
    stp.change_type(v2, "20 min tempo", "intervals", ladder_state={"intervals": {"step": "I1"}}, ctx=CTX)
    assert v2 == before


def test_easy_to_intervals_offers_ladder_step():
    easy = stp.change_type(with_main(tempo_t1(), 40, "easy"), None, "easy", ladder_state=STATE, ctx=CTX)["session_v2"]
    assert sum(s["params"]["minutes"] for s in easy["sections"]) == 60
    res = stp.change_type(easy, None, "intervals", ladder_state={"intervals": {"step": "I1"}}, ctx=CTX)
    assert res["sections_replaced"] is True
    assert res["session_v2"]["ladder_step"] == "I1"
    assert not validate_session(res["session_v2"])


def test_wrong_kind_and_unknown_rejected():
    """#2413: an unknown type is still refused; another kind now works on a planned session."""
    import pytest
    res = stp.change_type(tempo_t1(), None, "A_lower", ctx=CTX)
    assert res["session_v2"]["kind"] == "strength" and res["kind_changed"]
    with pytest.raises(ValueError):
        stp.change_type(tempo_t1(), None, "nope", ctx=CTX)


def test_type_options_listing():
    groups = {g["group"]: [t["label"] for t in g["types"]] for g in stp.type_options()}
    assert groups["Run"] == ["Easy", "Tempo", "Threshold", "Intervals", "Race pace", "Long", "Easy + strides", "Recovery"]
    assert groups["Strength"] == ["Lower (A)", "Upper / core (B)", "Light"]
    assert groups["Plyo"] == ["Plyo"]
    assert groups["Mobility"] == ["Mobility"]
