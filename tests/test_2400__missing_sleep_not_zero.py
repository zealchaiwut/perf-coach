"""#2400 — missing sleep is absent, not zero, in every sleep consumer; manual entry still works."""
from datetime import date

from backend.services import deficit_guard, habit_autofill, readiness_explanation


def test_deficit_guard_no_sleep_data_same_as_never_connected():
    never = deficit_guard.evaluate()
    only_baseline = deficit_guard.evaluate(sleep_baseline_hours=8.0)
    only_recent = deficit_guard.evaluate(sleep_recent_hours=0.0)
    assert never["active"] is False
    assert only_baseline == never
    assert only_recent == never  # a lone value is not a comparison; no warning without both sides


def test_habit_autofill_no_sleep_rows_ticks_nothing():
    vals = habit_autofill._compute_date_values("sleep.hours_min", [], [], sleep_dates=[], target_hours=7.5)
    assert vals == {}
    vals = habit_autofill._compute_date_values("sleep.hours_min", [], [], sleep_dates=None, target_hours=7.5)
    assert vals == {}


def test_habit_autofill_still_ticks_when_sleep_data_exists():
    d = date(2026, 12, 20)
    vals = habit_autofill._compute_date_values("sleep.hours_min", [], [], sleep_dates=[(d, 8.0)], target_hours=7.5)
    assert vals == {d: 1.0}


def test_readiness_explanation_formats_missing_sleep_as_dash_not_zero():
    assert readiness_explanation._fmt_value("sleep_hours", None) == "—"
    assert readiness_explanation._fmt_value("sleep_hours", 7.5) == "7.5h"
