"""#2315 refine ONE session (draft or kept) with AI: scoped options, validation, accept. No DB, no HTTP, stub LLM."""
from datetime import date
from types import SimpleNamespace

from backend.services import refine_session as rs
from backend.services import refinement_validation as rv


def _row(i, d, slot, variant, src="draft", status="draft", ex=()):
    v2 = {"slot": slot, "variant": variant, "sections": [{"exercises": [{"name": n} for n in ex]}] if ex else []}
    return {"id": f"s{i}", "planned_date": date(2026, 12, d), "session_type": "run", "name": slot,
            "session_v2": v2, "status": status, "plan_source": src}


# Thu 24 Dec 2026: a KEPT Strength A (plan_source "mine"), plus open drafts.
ROWS = [_row(1, 22, "easy", "easy"), _row(2, 24, "strength", "A_lower", src="mine", status="planned", ex=("Calf raise",)),
        _row(3, 26, "long", "long_easy")]
WS = date(2026, 12, 21)


def _state():
    return rv.build_week_state(WS, ROWS, {})


def test_kept_session_counts_as_editable_for_the_target_only():
    assert rs._as_editable(ROWS[1], "s2")["plan_source"] == "draft"
    assert rs._as_editable(ROWS[0], "s2") is ROWS[0]
    assert rv.validate_edit({"kind": "exercise_swap", "session_ref": "s2", "from": "Calf raise", "to": "Hip thrust",
                             "reason": "sore calf"}, _state()) is not None  # kept: the week owner refuses it


def test_validated_proposal_for_kept_strength_a_thu_24():
    out = {"edits": [{"kind": "exercise_swap", "session_ref": "s2", "from": "Calf raise", "to": "Hip thrust", "reason": "sore calf"}]}
    res = rs.scoped_edits(out, ROWS, "s2", _state(), allow_move=False)
    assert len(res) == 1 and res[0][1] is None


def test_edits_for_other_sessions_are_rejected():
    out = {"edits": [{"kind": "pick", "slot_ref": "s3", "option_id": "long:long_easy", "reason": "x"}]}
    assert rs.scoped_edits(out, ROWS, "s2", _state(), allow_move=False)[0][1] == "edit is not about this session"


def test_day_move_only_when_ticked():
    e = {"kind": "day_swap", "a": "2026-12-24", "b": "2026-12-22", "reason": "busy"}
    assert rs.scoped_edits({"edits": [e]}, ROWS, "s2", _state(), allow_move=False)[0][1] == "moving the session was not allowed"
    assert rs.scoped_edits({"edits": [e]}, ROWS, "s2", _state(), allow_move=True)[0][1] != "moving the session was not allowed"


def test_invalid_swap_is_not_a_change():
    out = {"edits": [{"kind": "exercise_swap", "session_ref": "s2", "from": "Calf raise", "to": "Banana", "reason": "x"}]}
    assert rs.scoped_edits(out, ROWS, "s2", _state(), allow_move=False)[0][1] is not None


def test_scoped_options_only_cover_the_target():
    o = rs._scoped_opts(ROWS, "s2", _state(), False)
    assert set(o["swaps"]) == {"s2"} and set(o["slots"]) <= {"s2"} and o["day_moves"] == []


def test_non_edit_kinds_dropped():
    out = {"edits": [{"kind": "flag", "reason": "x"}]}
    assert rs.scoped_edits(out, ROWS, "s2", _state(), allow_move=False)[0][1] is not None


def test_accept_keeps_kept_status_and_writes_via_owner():
    orm = {"s2": SimpleNamespace(id="s2", planned_date=date(2026, 12, 24), session_v2=ROWS[1]["session_v2"],
                                 structure=None, updated_at=None, plan_source="mine", status="planned")}
    rv._write({"kind": "exercise_swap", "session_ref": "s2", "from": "Calf raise", "to": "Hip thrust", "reason": "r"}, orm)
    assert orm["s2"].plan_source == "mine" and orm["s2"].status == "planned"
    assert orm["s2"].structure["sections"][0]["exercises"][0]["name"] == "Hip thrust"
