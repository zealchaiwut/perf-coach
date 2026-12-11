"""#2123 — an unreviewed run of unknown type never matches a plan on another day."""
from datetime import date

from backend.services.plan_matching import _types_compatible
from tests._plan_match_fixtures import P, W, run

TODAY = date(2026, 12, 20)


def test_unknown_type_not_compatible():
    p = P("a", date(2026, 12, 2), "Intervals", "interval", 45)
    assert not _types_compatible(p, W("w", date(2026, 12, 3), "Run", run_subtype=None))
    assert _types_compatible(p, W("w", date(2026, 12, 3), "Run", run_subtype="intervals"))


def test_unknown_run_does_not_match_quality_plan_next_day(monkeypatch):
    p = [P("a", date(2026, 12, 2), "Intervals", "interval", 45)]
    w = [W("w", date(2026, 12, 3), "Run", run_subtype=None, seconds=2700)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id is None and p[0].status == "missed_auto"
