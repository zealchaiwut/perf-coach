"""#2313 X-5: two bars (km, TSS), done|planned|draft on one track against the target owner."""
from pathlib import Path

from backend.services.week_targets import week_bars, week_targets

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()


def _items():
    return [
        {"kind": "run", "workout_id": "w1", "status": "done", "distance_km": 5.0, "tss": 40},
        {"kind": "run", "status": "planned", "distance_km": 4.5, "estimated_tss": 36},
        {"kind": "strength", "workout_id": "w2", "status": "done", "tss": 30},
    ]


def _bars(planned_km=22, tss=264):
    drafts = [{"kind": "run", "distance_km": 20.6, "estimated_tss": 100}]
    t = week_targets(items=_items(), drafts=drafts, planned_km=planned_km, planned_run_tss=tss, strength_target=2)
    return t, week_bars(t)


def test_targets_are_the_plan_not_last_week():  # criterion 1: 264 TSS and plan km
    _, b = _bars()
    assert b["tss"]["target"] == 264 and b["km"]["target"] == 22


def test_done_planned_draft_add_up_to_payload():  # criterion 2
    t, b = _bars()
    for key, src in (("km", "run_km"), ("tss", "run_tss")):
        assert (b[key]["done"], b[key]["planned"], b[key]["draft"]) == (t[src]["done"], t[src]["planned"], t[src]["draft"])
    assert b["km"]["line"] == "5 done · 4.5 planned · 20.6 draft / 22 km"


def test_over_target_warns_and_marker_in_track():
    _, b = _bars(planned_km=20)
    assert b["km"]["over"] and b["km"]["target_pct"] < 100
    assert abs(b["km"]["done_pct"] + b["km"]["planned_pct"] + b["km"]["draft_pct"] - 100) < 0.5


def test_strength_line_estimated():
    _, b = _bars()
    assert b["strength_line"].startswith("Strength 1 done · 0 planned · target 2 · gym load")


def test_view_has_bars_and_js_never_reads_prev_week():
    assert "bars" in (ROOT / "backend/services/week_view.py").read_text()
    assert "prev_week" not in JS and "wk-cmp" not in JS
    assert "#3A8FB7" in CSS and "#0F4C81" in CSS and "wk-bar--over" in CSS
