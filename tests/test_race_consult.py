"""Race list consult export: 90 days plus race and PB status points."""
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from backend.services.race_consult import WINDOW_DAYS, render_race_consult


def _race(**kw):
    base = dict(
        id=uuid4(),
        name="Bangsaen21",
        race_date=date(2026, 12, 20),
        distance_km=21.1,
        priority="B",
        role="pb",
        status="planned",
        goal_time_seconds=6900,
        planned_rpe=9,
        actual_time_seconds=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_export_includes_window_and_pb_point():
    pb = _race(
        name="Saucony 10K",
        race_date=date(2026, 10, 25),
        distance_km=10,
        role="pb",
        status="done",
        actual_time_seconds=3874,
        priority="B",
    )
    session = SimpleNamespace(
        workout_date=date(2026, 12, 16),
        name="Intervals 8 x 2 mins",
        workout_type="run",
        run_subtype="interval",
        distance_km=8.56,
        duration_seconds=3943,
        tss=81,
    )
    text = render_race_consult(
        _race(),
        today=date(2026, 12, 18),
        estimate_sec=7136,
        points=[pb],
        score_anchor=None,
        weeks=[{
            "week_end": "2026-12-20",
            "sessions": 1,
            "distance_km": 8.56,
            "tss": 81,
            "ctl": 48.0,
            "atl": 55.0,
            "tsb": -7.0,
        }],
        scores=[{"week_end": "2026-12-20", "endurance": 44.0, "speed": 54.0}],
        sessions=[session],
    )
    assert f"{WINDOW_DAYS} days" in text
    assert "Bangsaen21" in text
    assert "1:55:00" in text
    assert "1:58:56" in text
    assert "Saucony 10K" in text
    assert "PB" in text
    assert "1:04:34" in text
    assert "recalibrates" in text
    assert "Endurance 44.0" in text
    assert "Intervals 8 x 2 mins" in text
    assert "as this race" in text
    assert "## Races before this one" in text


def test_export_lists_races_scheduled_before_this_one():
    osaka = _race(
        name="Osaka Marathon",
        race_date=date(2027, 2, 28),
        distance_km=42.2,
        priority="A",
        role="a_race",
        goal_time_seconds=16200,
        planned_rpe=8,
    )
    bangsaen = _race(name="Bangsaen21", race_date=date(2026, 12, 20), priority="B", role="pb", planned_rpe=9)
    ram = _race(name="RAM Hero Run 2027", race_date=date(2027, 1, 10), priority="C", role="long_run", goal_time_seconds=None, planned_rpe=6)
    text = render_race_consult(
        osaka,
        today=date(2026, 12, 18),
        estimate_sec=16300,
        points=[],
        score_anchor=None,
        weeks=[],
        scores=[],
        sessions=[],
        before=[bangsaen, ram],
    )
    assert "## Races before this one" in text
    assert "Bangsaen21" in text
    assert "RAM Hero Run 2027" in text
    assert "goal 1:55:00" in text
    assert "Long run" in text
    assert "RPE 6" in text


def test_page_wires_consult_button_and_route():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    js = (root / "frontend/js/v3-season.js").read_text()
    api = (root / "backend/main.py").read_text()
    assert 'data-race-consult="' in js
    assert "/consult" in js
    assert '@app.get("/api/races/{race_id}/consult")' in api
