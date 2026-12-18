"""#2112 H-1: one week builder. The Week board and the Log calendar read the same cards."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from backend.services import week_view as wv

ROOT = Path(__file__).resolve().parents[1]
WS = date(2026, 12, 7)  # Mon 7 – Sun 13 Dec
TODAY = date(2026, 12, 11)


def _row(d, name, st="run", structure=None, **kw):
    base = dict(id=uuid.uuid4(), planned_date=d, session_type=st, name=name, structure=structure or {},
                notes=None, plan_source="coach", status="planned", matched_workout_id=None, skip_reason=None,
                match_swapped=False, user_id=uuid.uuid4(), created_at=None, count_as_done=False)
    base.update(kw)
    return SimpleNamespace(**base)


def _w(d, name, wt="run", sub=None, **kw):
    base = dict(id=uuid.uuid4(), name=name, workout_type=wt, run_subtype=sub, workout_date=d,
                start_time=datetime(d.year, d.month, d.day, 8, tzinfo=timezone.utc), tss=50.0, distance_km=8.0,
                duration_seconds=3000, strava_activity_pk=uuid.uuid4(), stryd_activity_pk=None, source="strava",
                remarks=None, zone2_minutes=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _race(d, name="Bangsaen21", pri="B"):
    return {d.isoformat(): {"id": "race-1", "kind": "race", "run_subtype": "race", "type_label": "Race",
                            "name": name, "priority": pri, "status": "planned", "state": "race",
                            "source": "season", "sources": ["season"], "estimated_tss": 155, "tss": 155,
                            "workout_id": None, "planned_id": None, "race_id": "1", "date": d.isoformat(),
                            "planned_date": d.isoformat()}}


def _build():
    global ws_workouts
    plan_run = _row(date(2026, 12, 9), "Intervals 6 × 800 m", structure={"run_subtype": "interval"})
    run = _w(date(2026, 12, 10), "Afternoon Run", sub="interval")
    plan_run.matched_workout_id, plan_run.status = run.id, "done_auto"
    gym = _w(date(2026, 12, 10), "Afternoon Workout", wt="Strength", tss=12.0, distance_km=None, strava_activity_pk=None)
    sharp = _row(date(2026, 12, 11), "Short sharpener 4 × 400 m", structure={"run_subtype": "tempo"})
    race_draft_row = _row(date(2026, 12, 13), "Bangsaen21", structure={"race": {"priority": "C"}})
    ws_workouts = [run, gym]
    return wv.build_week_view(
        [plan_run, sharp, race_draft_row], ws_workouts, WS, TODAY, estimate_tss=lambda r: 40,
        race_cards=_race(date(2026, 12, 13)),
    ), run, gym


def _item(v, d, name):
    day = next(x for x in v["days"] if x["date"] == d)
    return next(i for i in day["items"] if i["name"] == name)


def test_afternoon_run_on_thu_10_as_intervals_with_ghost_on_wed_9():
    v, run, _ = _build()
    it = _item(v, "2026-12-10", "Afternoon Run")
    assert it["type_label"] == "Intervals" and it["kind"] == "run"
    assert it["moved_from"]["date"] == "2026-12-09"
    wed = next(d for d in v["days"] if d["date"] == "2026-12-09")
    assert wed["ghosts"] and wed["ghosts"][0]["label"] == "done Thu \u21b6"
    assert not any(i["workout_id"] == str(run.id) for i in wed["items"])


def test_chip_comes_from_workout_not_plan_and_source_is_the_activity():
    v, _, _ = _build()
    it = _item(v, "2026-12-10", "Afternoon Run")
    assert it["sources"] == ["strava"] and it["plan_source"] == "coach"  # coach only in the note line
    strength = _item(v, "2026-12-10", "Afternoon Workout")
    assert strength["type_label"] == "Strength" and strength["kind"] == "strength"


def test_unreviewed_run_infers_subtype_never_from_plan():
    w = _w(date(2026, 12, 8), "Tempo thing", sub=None)
    assert wv.infer_run_subtype(w) == "tempo"
    assert wv.infer_run_subtype(_w(date(2026, 12, 8), "Morning Run", sub=None)) == "easy"


def test_short_sharpener_is_tempo():
    v, _, _ = _build()
    assert _item(v, "2026-12-11", "Short sharpener 4 × 400 m")["type_label"] == "Tempo"


def test_race_renders_once_as_season_card_with_priority():
    v, _, _ = _build()
    sun = next(d for d in v["days"] if d["date"] == "2026-12-13")
    assert [i["name"] for i in sun["items"]] == ["Bangsaen21"]
    assert sun["items"][0]["kind"] == "race" and sun["items"][0]["priority"] == "B"
    assert sun["items"][0]["type_label"] == "Race"


def test_week_board_and_log_calendar_payloads_are_equal(monkeypatch):
    """Same week -> same cards from week_payload (Week board) and training_month (Log calendar)."""
    from backend.services import revamp_week_board as rwb, training_load, training_month as tm, training_prefs

    v, _, _ = _build()
    monkeypatch.setattr(wv, "week_view", lambda s, u, ws, today=None: v)
    monkeypatch.setattr(tm, "week_view", lambda s, u, ws, today=None: v)
    monkeypatch.setattr(rwb, "draft_rows_for_week", lambda *a, **k: [])
    monkeypatch.setattr(training_prefs, "active_dict", lambda *a, **k: {"payload": {}})
    monkeypatch.setattr(training_load, "estimate_historical_pace_and_tss", lambda *a, **k: None)
    monkeypatch.setattr(tm, "_week_target_meta", lambda *a, **k: {})
    board = wv.week_payload(uuid.uuid4(), WS, session=SimpleNamespace(), today=TODAY)
    month = tm.training_month(SimpleNamespace(), uuid.uuid4(), date(2026, 12, 1), today=TODAY)
    week = next(w for w in month["weeks"] if w["week_start"] == WS.isoformat())
    for bd, md in zip(board["days"], week["days"]):
        assert bd["date"] == md["date"]
        strip = lambda items: [{k: x for k, x in i.items() if k != "who"} for i in items]  # noqa: E731
        assert strip(md["items"]) == bd["items"]
        assert md["ghosts"] == bd["ghosts"]


def test_old_builders_are_gone():
    src = (ROOT / "backend/services/revamp_week_board.py").read_text(encoding="utf-8")
    for name in ("def week_board", "def _planned_board_item", "def _logged_board_item", "_season_race_items"):
        assert name not in src
    tm = (ROOT / "backend/services/training_month.py").read_text(encoding="utf-8")
    assert "_workout_item(" not in tm.split("def training_month")[1]
