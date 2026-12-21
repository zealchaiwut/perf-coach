"""#2255: plyo_count, hours_available and hard_days_apart_hours change the drafts."""
from datetime import date

from backend.services.week_draft import draft_week, hard_days_check

WS = date(2026, 12, 21)
LEGACY = {"day_roles": ["strength", "strength", "quality", "run", "rest", "run", "long"]}  # pre-#2274 default layout


def _mins(specs):
    return sum(s["structure"]["duration_minutes"] for s in specs if not s["structure"].get("race"))


def test_plyo_count_zero_drops_plyo():
    specs = draft_week(WS, phase="build", training_tss=300, settings={"plyo_count": 0})
    assert not [s for s in specs if s["session_type"] == "plyo"]


def test_plyo_count_default_keeps_plyo():
    specs = draft_week(WS, phase="build", training_tss=300, settings=LEGACY)
    assert len([s for s in specs if s["session_type"] == "plyo"]) == 1


def test_hours_available_caps_and_notes():
    notes = []
    specs = draft_week(WS, phase="build", training_tss=300, settings={**LEGACY, "hours_available": 5}, notes_out=notes)
    assert _mins(specs) <= 300
    assert any(n.startswith("Capped at 5 h") for n in notes)


def test_long_run_never_below_60_percent():
    # #2271: the planned long run is sized from the week; the hours cap keeps >= 60 % of it.
    full = draft_week(WS, phase="build", training_tss=300, settings={"hours_available": 40}, notes_out=[])
    planned = [s for s in full if s["structure"].get("run_subtype") == "longrun"][0]["structure"]["duration_minutes"]
    specs = draft_week(WS, phase="build", training_tss=300, settings={"hours_available": 2}, notes_out=[])
    long = [s for s in specs if s["structure"].get("run_subtype") == "longrun"]
    assert long and all(s["structure"]["duration_minutes"] >= 0.6 * planned - 1 for s in long)


def test_hours_not_binding_adds_no_note():
    notes = []
    draft_week(WS, phase="build", training_tss=300, settings={"hours_available": 20}, notes_out=notes)
    assert not any("Capped" in n for n in notes)


def test_hard_days_check_rule():
    items = [{"kind": "run", "run_subtype": "interval", "date": "2026-12-23"},
             {"kind": "run", "run_subtype": "longrun", "date": "2026-12-24"}]
    r = hard_days_check(items, 48)
    assert not r["ok"] and r["violations"][0]["gap_hours"] == 24
    assert hard_days_check(items, 24)["ok"]
    assert hard_days_check(items[:1], 72)["ok"]


def test_hard_day_moved_to_later_compatible_day():
    roles = ["run", "run", "quality", "long", "run", "run", "run"]  # quality Wed, long Thu: 24 h
    notes = []
    specs = draft_week(WS, phase="build", training_tss=300, notes_out=notes,
                       settings={"day_roles": roles, "plyo_count": 0, "hours_available": 40})
    assert hard_days_check(specs, 48)["ok"]
    assert any("Moved to" in (x["notes"] or "") for x in specs)


def test_hard_day_kept_with_note_when_nothing_fits():
    roles = ["rest", "rest", "quality", "long", "rest", "rest", "rest"]  # #2271: only Wed and Thu are open
    notes = []
    specs = draft_week(WS, phase="build", training_tss=300, notes_out=notes,
                       settings={"day_roles": roles, "plyo_count": 0, "hours_available": 40})
    assert not hard_days_check(specs, 48)["ok"]
    assert any("no free day fits" in (x["notes"] or "") for x in specs)
