"""#2133 — a tempo/interval run never satisfies a long run, nor a long run a quality plan."""
from datetime import date

from tests._plan_match_fixtures import P, W, run, week_30_nov

TODAY = date(2026, 12, 13)


def test_tempo_6_dec_does_not_count_for_long_run(monkeypatch):
    plans, works = week_30_nov()
    run(plans, works, TODAY, monkeypatch)
    long_run = next(p for p in plans if p.id == "sun-long")
    assert long_run.matched_workout_id is None
    assert long_run.status == "missed_auto"


def test_long_run_does_not_satisfy_tempo_plan(monkeypatch):
    p = [P("t", date(2026, 12, 6), "Tempo 5 km", "tempo", 50)]
    w = [W("w", date(2026, 12, 6), "Long run", "run", "longrun", 3000)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id is None


def test_interval_does_not_satisfy_long_run_by_name(monkeypatch):
    p = [P("l", date(2026, 12, 6), "Long run 20 km", "longrun", 120)]
    w = [W("w", date(2026, 12, 6), "Intervals 6 x 800", "run", None, 3600)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id is None


def test_matching_tempo_plan_still_matches_tempo(monkeypatch):
    p = [P("t", date(2026, 12, 6), "Tempo 6 x 6", "tempo", 60)]
    w = [W("w", date(2026, 12, 6), "Tempo 6 × 6 mins", "run", "tempo", 3600)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id == "w"


def test_manual_link_is_respected(monkeypatch):
    p = [P("l", date(2026, 12, 6), "Long run 20 km", "longrun", 120, status="done_manual")]
    p[0].matched_workout_id = "w"
    w = [W("w", date(2026, 12, 6), "Tempo", "run", "tempo", 3600)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id == "w" and p[0].status == "done_manual"
