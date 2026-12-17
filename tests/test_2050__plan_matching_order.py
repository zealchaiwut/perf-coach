"""#2050 — matching order: same day/kind, same day any run, ±1 day only if open."""
from datetime import date

from tests._plan_match_fixtures import P, W, run

TODAY = date(2026, 12, 20)


def test_same_day_same_kind_beats_adjacent_day(monkeypatch):
    p = [P("a", date(2026, 12, 2), "Easy", "easy", 45)]
    w = [W("w-adj", date(2026, 12, 1), "Run", run_subtype="easy", seconds=2700),
         W("w-same", date(2026, 12, 2), "Run", run_subtype="easy", seconds=2000)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id == "w-same"


def test_never_match_across_more_than_one_day(monkeypatch):
    p = [P("a", date(2026, 12, 2), "Easy", "easy", 45)]
    w = [W("w", date(2026, 12, 4), "Run", run_subtype="easy", seconds=2700)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].status == "missed_auto" and p[0].matched_workout_id is None


def test_never_match_run_to_strength_or_reverse(monkeypatch):
    p = [P("s", date(2026, 12, 2), "Strength A", session_type="strength"),
         P("r", date(2026, 12, 10), "Easy", "easy", 45)]
    w = [W("wr", date(2026, 12, 2), "Run", "run", "easy", 2700),
         W("ws", date(2026, 12, 10), "Gym", "strength", seconds=3000)]
    run(p, w, TODAY, monkeypatch)
    assert all(x.matched_workout_id is None and x.status == "missed_auto" for x in p)


def test_adjacent_day_only_if_plan_still_open(monkeypatch):
    # Mon plan is taken by the Mon workout; Tue workout must not steal it,
    # and Tue plan (open) takes the Tue workout.
    p = [P("mon", date(2026, 12, 1), "Easy", "easy", 45), P("tue", date(2026, 12, 2), "Easy", "easy", 45)]
    w = [W("wm", date(2026, 12, 1), "Run", run_subtype="easy", seconds=2700),
         W("wt", date(2026, 12, 2), "Run", run_subtype="easy", seconds=2700)]
    run(p, w, TODAY, monkeypatch)
    assert (p[0].matched_workout_id, p[1].matched_workout_id) == ("wm", "wt")


def test_adjacent_day_match_when_plan_open(monkeypatch):
    p = [P("fri", date(2026, 12, 4), "Easy", "easy", 45)]
    w = [W("sat", date(2026, 12, 5), "Run", run_subtype="easy", seconds=2700)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].status == "done_auto" and p[0].matched_workout_id == "sat"


def test_best_run_type_and_duration_wins(monkeypatch):
    p = [P("a", date(2026, 12, 2), "Tempo", "tempo", 60)]
    w = [W("easy", date(2026, 12, 2), "Run", run_subtype="easy", seconds=3600),
         W("tempo", date(2026, 12, 2), "Run", run_subtype="tempo", seconds=3300)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].matched_workout_id == "tempo"


def test_unmatched_workout_is_unplanned_and_missed_plan(monkeypatch):
    p = [P("a", date(2026, 12, 2), "Intervals", "interval", 50), P("rest", date(2026, 12, 3), "Rest", session_type="rest")]
    w = [W("w", date(2026, 12, 2), "Evening Run", run_subtype="easy", seconds=2700)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].status == "missed_auto" and p[0].matched_workout_id is None
    assert p[1].status == "planned"  # rest is never missed


def test_future_plan_stays_planned(monkeypatch):
    p = [P("a", date(2026, 12, 25), "Easy", "easy", 45)]
    run(p, [], TODAY, monkeypatch)
    assert p[0].status == "planned"
