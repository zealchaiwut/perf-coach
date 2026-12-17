"""#2050 — the real 30 Nov – 6 Dec 2026 week."""
from datetime import date

from tests._plan_match_fixtures import week_30_nov, run

TODAY = date(2026, 12, 7)


def _by(plans):
    return {p.id: p for p in plans}


def test_wed_evening_run_never_intervals(monkeypatch):
    plans, works = week_30_nov()
    run(plans, works, TODAY, monkeypatch)
    for p in plans:
        if p.matched_workout_id == "wed-run":
            assert p.id == "wed-easy"
    assert _by(plans)["tue-int"].matched_workout_id != "wed-run"


def test_fri_intervals_matches_fri_plan(monkeypatch):
    plans, works = week_30_nov()
    run(plans, works, TODAY, monkeypatch)
    assert _by(plans)["fri-int"].matched_workout_id == "fri-int"
    assert _by(plans)["sat-easy"].matched_workout_id is None
    assert _by(plans)["sat-easy"].status == "missed_auto"


def test_sun_tempo_does_not_count_for_long_run(monkeypatch):
    # #2133 supersedes the old swap: a tempo never satisfies a long run.
    plans, works = week_30_nov()
    run(plans, works, TODAY, monkeypatch)
    sun = _by(plans)["sun-long"]
    assert sun.matched_workout_id is None


def test_tue_strength_not_stolen_from_mon_when_mon_open(monkeypatch):
    # Tue strength is ±1 day of Mon's open plan: it may take Mon's plan
    # (nothing is planned Tue), and must not be matched to anything else.
    plans, works = week_30_nov()
    run(plans, works, TODAY, monkeypatch)
    assert _by(plans)["mon-str"].matched_workout_id == "tue-str"


def test_tue_strength_prefers_same_day_plan(monkeypatch):
    from tests._plan_match_fixtures import P
    plans, works = week_30_nov()
    plans.append(P("tue-str", date(2026, 12, 1), "Strength B · upper", session_type="strength"))
    run(plans, works, TODAY, monkeypatch)
    by = _by(plans)
    assert by["tue-str"].matched_workout_id == "tue-str"
    assert by["mon-str"].status == "missed_auto"
