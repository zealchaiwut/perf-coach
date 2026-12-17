"""Same-day planned slots beat ±1-day auto-match (Tue lift → Tue, Mon missed)."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from backend import models as m
from backend.services import plan_matching as pm
from backend.services.plan_match_apply import apply_planned_session_to_workout
from backend.services.week_view import build_week_view


class _P:
    def __init__(self, **kw):
        self.user_id = kw.get("user_id", "u1")
        self.session_type = kw.get("session_type", "strength")
        self.status = kw.get("status", "planned")
        self.planned_date = kw.get("planned_date")
        self.matched_workout_id = kw.get("matched_workout_id")
        self.structure = kw.get("structure") or {"duration_minutes": 45, "target_tss": 30}
        self.updated_at = None
        self.id = kw.get("id", "p1")
        self.name = kw.get("name", "Strength A")
        self.notes = None
        self.plan_source = "support"


class _W:
    def __init__(self, **kw):
        self.id = kw.get("id", "w1")
        self.workout_type = kw.get("workout_type", "strength")
        self.workout_date = kw.get("workout_date")
        self.duration_seconds = kw.get("duration_seconds", 5044)
        self.source = kw.get("source", "strava")
        self.tss = kw.get("tss")
        self.tss_source = kw.get("tss_source")


class _Q:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self, planned, workouts):
        self.planned = planned
        self.workouts = workouts

    def query(self, model):
        if model is m.PlannedSession:
            return _Q(self.planned)
        if model is m.Workout:
            return _Q(self.workouts)
        return _Q([])

    def commit(self):
        pass

    def get(self, model, pk):
        return next((w for w in self.workouts if w.id == pk), None)


def test_tuesday_lift_ticks_tuesday_and_marks_monday_missed(monkeypatch):
    mon, tue = date(2026, 11, 30), date(2026, 12, 1)
    planned = [
        _P(id="mon", planned_date=mon, status="done_auto", matched_workout_id="w1"),
        _P(id="tue", planned_date=tue, status="planned"),
    ]
    workouts = [_W(id="w1", workout_date=tue, tss=30.0, tss_source="manual")]
    monkeypatch.setattr(pm, "today_bangkok", lambda: tue)
    pm.reconcile_user(_FakeSession(planned, workouts), "00000000-0000-0000-0000-000000000001")
    by_id = {p.id: p for p in planned}
    assert by_id["tue"].status == "done_auto"
    assert by_id["tue"].matched_workout_id == "w1"
    assert by_id["mon"].status == "missed_auto"
    assert by_id["mon"].matched_workout_id is None
    assert workouts[0].tss is None


def test_friday_plan_saturday_workout_still_auto_matches(monkeypatch):
    fri, sat = date(2026, 7, 17), date(2026, 7, 18)
    planned = [_P(id="fri", session_type="run", planned_date=fri, structure={"blocks": [{"duration_min": 60}]})]
    workouts = [_W(id="w1", workout_type="run", workout_date=sat, duration_seconds=3600, source="strava")]
    monkeypatch.setattr(pm, "today_bangkok", lambda: date(2026, 7, 20))
    pm.reconcile_user(_FakeSession(planned, workouts), "00000000-0000-0000-0000-000000000001")
    assert planned[0].status == "done_auto"
    assert planned[0].matched_workout_id == "w1"


def test_apply_skips_strava_tss_and_exercises():
    planned = SimpleNamespace(structure={"target_tss": 30, "exercises": [{"name": "Squat", "sets": 3, "state": "done"}]})
    workout = SimpleNamespace(id="w1", tss=None, tss_source=None, source="strava")
    session = SimpleNamespace()
    session.query = lambda *a, **k: SimpleNamespace(filter=lambda *a, **k: SimpleNamespace(count=lambda: 0))
    added = []
    session.add = added.append
    stats = apply_planned_session_to_workout(session, planned, workout)
    assert stats["tss_applied"] is False
    assert workout.tss is None
    assert stats["exercises_added"] == 0
    assert added == []


def test_board_item_uses_logged_duration_when_matched():
    row = _P(planned_date=date(2026, 12, 1), status="done_auto", matched_workout_id="w1")
    row.id = "p1"
    workout = _W(id="w1", workout_date=date(2026, 12, 1), duration_seconds=5044, tss=None)
    for k, v in dict(name="Run", workout_type="run", run_subtype=None, start_time=None, distance_km=None,
                     strava_activity_pk=None, stryd_activity_pk=None, source=None, remarks=None, zone2_minutes=None).items():
        if not hasattr(workout, k):
            setattr(workout, k, v)
    v = build_week_view([row], [workout], date(2026, 12, 1), date(2026, 12, 1))
    item = next(i for d in v["days"] for i in d["items"] if i["workout_id"] == "w1")
    assert item["duration_min"] == 84
    assert item["logged_tss"] is None
    assert item["status"] == "done"
