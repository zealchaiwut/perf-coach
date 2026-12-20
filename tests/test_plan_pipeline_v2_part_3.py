"""Plan pipeline v2 part 3 — matching (the ops/draft halves were removed in #2257)."""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from backend.services import plan_matching as pm


# ── Matching ──────────────────────────────────────────────────────────────────

class _P:
    def __init__(self, **kw):
        self.session_type = kw.get("session_type", "run")
        self.status = kw.get("status", "planned")
        self.planned_date = kw.get("planned_date")
        self.matched_workout_id = kw.get("matched_workout_id")
        self.structure = kw.get("structure")
        self.updated_at = None
        self.id = kw.get("id", "p1")


class _W:
    def __init__(self, **kw):
        self.id = kw.get("id", "w1")
        self.workout_type = kw.get("workout_type", "run")
        self.workout_date = kw.get("workout_date")
        self.duration_seconds = kw.get("duration_seconds", 3600)


def test_fri_plan_sat_workout_not_missed(monkeypatch):
    """Fri plan + Sat workout in ±1 window → matched (auto or review), never missed."""
    fri = date(2026, 7, 17)
    sat = date(2026, 7, 18)
    planned = [_P(planned_date=fri, structure={"blocks": [{"duration_min": 60}]})]
    workouts = [_W(id="w1", workout_date=sat, duration_seconds=3600)]

    class Q:
        def __init__(self, rows):
            self._rows = rows
        def filter(self, *a, **k):
            return self
        def all(self):
            return self._rows

    from backend import models as m

    class FakeSession:
        def query(self, model):
            if model is m.PlannedSession:
                return Q(planned)
            if model is m.Workout:
                return Q(workouts)
            return Q([])
        def commit(self):
            pass

    monkeypatch.setattr(pm, "_date", SimpleNamespace(today=lambda: date(2026, 7, 20)))
    pm.reconcile_user(FakeSession(), "00000000-0000-0000-0000-000000000001")
    assert planned[0].status == "done_auto"
    assert planned[0].matched_workout_id == "w1"


def test_nothing_in_window_missed_auto(monkeypatch):
    monday = date(2026, 7, 13)
    planned = [_P(planned_date=monday, structure={"blocks": [{"duration_min": 40}]})]

    class Q:
        def filter(self, *a, **k):
            return self
        def all(self):
            return planned if self._kind == "p" else []
        def __init__(self, kind):
            self._kind = kind

    from backend import models as m

    class FakeSession:
        def query(self, model):
            if model is m.PlannedSession:
                return Q("p")
            return Q("w")
        def commit(self):
            pass

    monkeypatch.setattr(pm, "_date", SimpleNamespace(today=lambda: date(2026, 7, 20)))
    pm.reconcile_user(FakeSession(), "00000000-0000-0000-0000-000000000001")
    assert planned[0].status == "missed_auto"


def test_missed_manual_excluded_from_sweep(monkeypatch):
    monday = date(2026, 7, 13)
    planned = [_P(planned_date=monday, status="missed_manual")]

    class Q:
        def __init__(self, kind):
            self._kind = kind
        def filter(self, *a, **k):
            return self
        def all(self):
            return planned if self._kind == "p" else []

    from backend import models as m

    class FakeSession:
        def query(self, model):
            return Q("p" if model is m.PlannedSession else "w")
        def commit(self):
            pass

    monkeypatch.setattr(pm, "_date", SimpleNamespace(today=lambda: date(2026, 7, 20)))
    pm.reconcile_user(FakeSession(), "00000000-0000-0000-0000-000000000001")
    assert planned[0].status == "missed_manual"
