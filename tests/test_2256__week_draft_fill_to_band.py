"""#2256: drafts fill up to the week target band, with notes; long run share is a real check."""
from datetime import date

from backend.services.week_draft import LONG_RUN_SHARE_MAX, draft_week, long_run_share_check

WS = date(2026, 12, 21)


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run" and not s["structure"].get("race")]


def _total(specs):
    return sum(s["estimated_tss"] for s in specs if s["session_type"] in ("run", "strength", "plyo")
               and not s["structure"].get("race"))


def test_build_week_under_target_fills_band_with_notes():
    under = _total(draft_week(WS, phase="build", training_tss=300))  # natural draft ~301
    target = 340  # band floor 306 > natural draft
    notes = []
    specs = draft_week(WS, phase="build", training_tss=target, notes_out=notes)
    assert _total(specs) > under
    assert any("to reach the week target" in n for n in notes)
    assert any(" → " in n for n in notes)


def test_fill_reaches_band_when_possible():
    target = 340
    specs = draft_week(WS, phase="build", training_tss=target, notes_out=[])
    assert target * 0.9 - 1 <= _total(specs) <= target * 1.1 + 1


def test_unreachable_target_says_so_and_never_invents_tss():
    notes = []
    specs = draft_week(WS, phase="build", training_tss=2000, notes_out=notes)
    assert any("Week target not reached" in n for n in notes)
    for s in _runs(specs):
        assert s["estimated_tss"] <= s["structure"]["duration_minutes"] * 0.85 ** 2 * 100 / 60 + 0.5


def test_limits_respected():
    specs = draft_week(WS, phase="build", training_tss=2000, notes_out=[])
    for s in _runs(specs):
        sub = s["structure"].get("run_subtype")
        if sub == "easy":
            assert s["structure"]["duration_minutes"] <= 60 or "recovery" in (s["notes"] or "")
        if sub == "longrun":
            assert s["structure"]["duration_minutes"] <= 150 or s["structure"]["duration_minutes"] <= 125


def test_hours_available_respected_when_filling():
    specs = draft_week(WS, phase="build", training_tss=900, settings={"hours_available": 6}, notes_out=[])
    mins = sum(s["structure"]["duration_minutes"] for s in specs if not s["structure"].get("race"))
    assert mins <= 360 + 1


def test_closed_days_never_filled():
    days = []
    for i in range(7):
        ph = "recovery" if i < 4 else ("blocked" if i == 6 else "build")
        days.append({"date": date.fromordinal(WS.toordinal() + i).isoformat(), "phase": ph, "label": "Travel"})
    specs = draft_week(WS, phase="build", training_tss=900, days=days, notes_out=[])
    for s in specs:
        wd = (s["planned_date"] - WS).days
        if wd == 6:
            assert s["session_type"] != "run"
        if wd < 4 and s["session_type"] == "run":
            assert s["structure"]["duration_minutes"] <= 35  # recovery easy run, untouched


def test_long_run_share_constant_and_check():
    assert LONG_RUN_SHARE_MAX == 0.30
    ok = long_run_share_check([{"run_subtype": "longrun", "estimated_tss": 30}, {"estimated_tss": 100}])
    assert ok["ok"] and ok["max"] == 0.30
    bad = long_run_share_check([{"run_subtype": "longrun", "estimated_tss": 60}, {"estimated_tss": 40}])
    assert not bad["ok"]


def test_fill_never_lengthens_long_run_past_share_limit():
    base = [s for s in draft_week(WS, phase="build", training_tss=300) if s["structure"].get("run_subtype") == "longrun"]
    filled = [s for s in draft_week(WS, phase="build", training_tss=2000, notes_out=[])
              if s["structure"].get("run_subtype") == "longrun"]
    # the template long run already exceeds the share; fill must not lengthen it further
    assert filled[0]["structure"]["duration_minutes"] <= base[0]["structure"]["duration_minutes"]
