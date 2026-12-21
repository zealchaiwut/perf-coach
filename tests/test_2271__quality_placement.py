"""#2271 AC: recovery and blocked days are never used for quality; hard days stay apart; placement rules."""
from datetime import date, timedelta

from backend.services.week_draft import draft_week, hard_days_check

WS = date(2026, 1, 19)
QUALITY = ("threshold", "intervals", "race_pace")


def _q(specs):
    return [s for s in specs if (s["structure"] or {}).get("slot") in QUALITY]


def _days(phases):
    return [{"date": (WS + timedelta(days=i)).isoformat(), "phase": p} for i, p in enumerate(phases)]


def test_main_on_first_quality_role_day_second_on_the_other():
    roles = ["run", "quality", "run", "run", "quality", "run", "long"]
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[],
                    settings={"day_roles": roles})
    days = sorted((s["planned_date"] - WS).days for s in _q(sp))
    assert days == [1, 4]


def test_recovery_and_blocked_days_never_get_quality():
    phases = ["build", "recovery", "build", "build", "blocked", "build", "build"]
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[],
                    days=_days(phases))
    for s in _q(sp):
        assert phases[(s["planned_date"] - WS).days] == "build"
    assert not [s for s in sp if (s["planned_date"] - WS).days == 4]  # blocked day: nothing drafted


def test_hard_days_stay_48h_apart_and_not_day_before_long():
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[])
    assert hard_days_check(sp, 48)["ok"]
    long_day = next((s["planned_date"] for s in sp if s["structure"].get("run_subtype") == "longrun"))
    assert all(s["planned_date"] != long_day - timedelta(days=1) for s in _q(sp))


def test_single_quality_day_second_session_goes_to_a_run_day_48h_apart():
    roles = ["run", "run", "quality", "run", "rest", "run", "long"]
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[],
                    settings={"day_roles": roles})
    assert len(_q(sp)) == 2
    assert hard_days_check(sp, 48)["ok"]


def test_second_quality_becomes_easy_strides_with_note_when_nothing_fits():
    roles = ["rest", "rest", "quality", "long", "rest", "rest", "rest"]
    notes = []
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=notes,
                    settings={"day_roles": roles, "plyo_count": 0, "hours_available": 40})
    assert len(_q(sp)) <= 1
    assert any("easy + strides" in n for n in notes)  # the note is always in the week notes
    assert hard_days_check(sp, 48)["ok"] or len(_q(sp)) == 1


def test_gym_shares_a_quality_day_run_first():
    roles = ["quality", "run", "quality", "run", "rest", "run", "long"]
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[],
                    settings={"day_roles": roles})
    assert sum(1 for s in sp if s["session_type"] == "strength") == 2
    for st in (s for s in sp if s["session_type"] == "strength"):
        same_day = [s for s in sp if s["planned_date"] == st["planned_date"] and s["session_type"] == "run"]
        if same_day:
            assert "run" in (st["notes"] or "").lower()
