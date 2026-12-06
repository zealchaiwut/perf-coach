"""#2050 — swapped matches: a different run type takes the plan."""
from datetime import date

from tests._plan_match_fixtures import P, W, run

TODAY = date(2026, 12, 20)


def test_tempo_on_long_run_day_is_swapped(monkeypatch):
    p = [P("long", date(2026, 12, 6), "Long run 20 km", "longrun", 120)]
    w = [W("t", date(2026, 12, 6), "Tempo 6 × 6 mins", run_subtype="tempo", seconds=3600)]
    res = run(p, w, TODAY, monkeypatch)
    assert p[0].status == "done_auto" and p[0].matched_workout_id == "t"
    assert p[0].match_swapped is True
    assert res["changes"][0]["swapped"] is True


def test_same_type_match_not_swapped(monkeypatch):
    p = [P("a", date(2026, 12, 6), "Tempo", "tempo", 60)]
    w = [W("t", date(2026, 12, 6), "Tempo", run_subtype="tempo", seconds=3600)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].match_swapped is False


def test_rerun_is_idempotent_and_heals_stale_swap(monkeypatch):
    p = [P("a", date(2026, 12, 6), "Tempo", "tempo", 60)]
    p[0].match_swapped = True
    w = [W("t", date(2026, 12, 6), "Tempo", run_subtype="tempo", seconds=3600)]
    run(p, w, TODAY, monkeypatch)
    assert p[0].match_swapped is False
    assert run(p, w, TODAY, monkeypatch)["updated"] == 0


def test_serializer_exposes_match_swapped():
    from backend.main import _planned_session_dict
    from tests._plan_match_fixtures import P as PS
    p = PS("x", date(2026, 12, 6), "n", "tempo", 60)
    p.match_swapped = True
    p.created_at = p.updated_at = None
    import uuid
    p.id = uuid.uuid4(); p.plan_source = "coach"; p.notes = None
    assert _planned_session_dict(p)["match_swapped"] is True
