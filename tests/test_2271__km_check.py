"""#2271 AC: slot minutes / the profile's paces land within ±10 % of planned_km, else easy minutes adjust with a note."""
from datetime import date

from backend.services import week_slots
from backend.services.week_draft import draft_week

WS = date(2026, 1, 19)


def _km(specs, pace=360):
    return sum(week_slots.run_km(s["structure"]["duration_minutes"], s["structure"].get("run_subtype") or "easy",
                                 s["structure"].get("intensity_mix"), pace)
               for s in specs if s["session_type"] == "run")


def test_km_check_factor():
    assert week_slots.km_check(50, 50) is None
    assert week_slots.km_check(54, 50) is None  # inside ±10 %
    assert week_slots.km_check(40, 50) == 1.25
    assert week_slots.km_check(60, 50) < 1


def test_easy_minutes_move_toward_planned_km_with_a_note():
    notes = []
    base = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[])
    km0 = _km(base)
    want = km0 * 1.2
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, planned_km=want,
                    notes_out=notes)
    assert any("fit" in n and "km" in n for n in notes)
    assert _km(sp) >= km0


def test_no_note_when_within_ten_percent():
    notes = []
    base = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, notes_out=[])
    draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=360, planned_km=_km(base) * 1.05,
               notes_out=notes)
    assert not any("km" in n and "adjusted" in n for n in notes)


def test_pace_changes_km_not_tss_owner():
    fast = week_slots.run_km(60, "easy", pace=300)
    slow = week_slots.run_km(60, "easy", pace=400)
    assert fast > slow
