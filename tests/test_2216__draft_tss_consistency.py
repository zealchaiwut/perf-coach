"""#2216 — a draft Easy 35 min shows the same TSS everywhere (this week, next week, recovery week)."""
from datetime import date

import pytest

from backend.services.training_load import estimate_planned_session_metrics, run_tss_from_minutes
from backend.services.week_draft import draft_week

BASELINE = {"run_pace_min_per_km": {}, "run_tss_per_min": None, "strength_tss_per_min": None}
EASY35 = round(run_tss_from_minutes(35, "easy"))  # ~29


def _easy35(specs):
    return [s for s in specs if s["name"] == "Easy 35 min"]


def _shown(spec):
    """What Week / next-week strip / Home display: the one estimator on the draft's structure."""
    return estimate_planned_session_metrics(BASELINE, spec["session_type"], spec["structure"])["estimated_tss"]


@pytest.mark.parametrize("label,ws,phase,budget", [
    ("this week", date(2026, 12, 14), "taper", 250),
    ("next week", date(2026, 12, 21), "taper", 200),
    ("recovery week", date(2026, 12, 21), "taper", 400),  # low volume vs. big budget: must not inflate
])
def test_easy35_same_everywhere(label, ws, phase, budget):
    specs = draft_week(ws, phase=phase, training_tss=budget)
    easies = _easy35(specs)
    assert easies, f"{label}: expected an Easy 35 min draft"
    for s in easies:
        assert s["estimated_tss"] == pytest.approx(EASY35, abs=1.0)
        assert _shown(s) == EASY35
        assert s["estimated_tss"] < 40  # never ~118


def test_budget_never_inflates_draft():
    small = draft_week(date(2026, 12, 21), phase="taper", training_tss=60)
    huge = draft_week(date(2026, 12, 21), phase="taper", training_tss=900)
    for s in _easy35(huge):
        assert s["estimated_tss"] <= EASY35 + 0.5


def test_estimator_guard_easy_per_hour_in_easy_range():
    inflated = {"run_subtype": "easy", "duration_minutes": 35, "target_tss": 118}
    got = estimate_planned_session_metrics(BASELINE, "run", inflated)["estimated_tss"]
    assert got == EASY35
    assert got / (35 / 60) <= 100 * 0.7 ** 2 * 1.25  # TSS/hour within the easy range
    # a sane pin is kept
    ok = {"run_subtype": "easy", "duration_minutes": 35, "target_tss": 30}
    assert estimate_planned_session_metrics(BASELINE, "run", ok)["estimated_tss"] == 30


def test_tight_budget_still_same_on_every_screen():
    """Down-fit to a tight budget is the draft's own value; screens must still agree with it."""
    for s in _easy35(draft_week(date(2026, 12, 21), phase="taper", training_tss=90)):
        assert _shown(s) == round(s["estimated_tss"])
        assert s["estimated_tss"] <= EASY35 + 0.5
