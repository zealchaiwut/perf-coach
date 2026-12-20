"""#2250: draft_week honours per-day windows."""
from datetime import date

from backend.services.week_draft import draft_week

WS = date(2026, 12, 21)
DAYS = [{"date": f"2026-12-{21 + i}", "phase": p} for i, p in
        enumerate(["recovery"] * 4 + ["build", "build", "blocked"])]
DAYS[6]["label"] = "Travel"


def _by_date(specs):
    return {s["planned_date"].day: s for s in specs}


def test_recovery_easy_or_rest_blocked_nothing_long_moved():
    notes = []
    specs = draft_week(WS, phase="recovery", training_tss=250, days=DAYS, notes_out=notes)
    by = _by_date(specs)
    for d in (21, 22, 23, 24):
        assert by[d]["session_type"] == "rest" or (by[d]["session_type"] == "run" and by[d]["structure"]["run_subtype"] == "easy")
    assert 27 not in by
    assert by[26]["structure"]["run_subtype"] == "longrun"
    assert any("Long run moved to Sat" in n and "Sun is Travel" in n for n in notes)
    assert not any(s["session_type"] in ("strength", "plyo") and s["planned_date"].day in (21, 22, 23, 24, 27) for s in specs)


def test_no_days_equals_regression():
    for phase in ("build", "taper"):
        a = draft_week(WS, phase=phase, training_tss=300)
        open_days = [{"date": "x", "phase": phase}] * 7
        b = draft_week(WS, phase=phase, training_tss=300, days=open_days)
        assert a == b
