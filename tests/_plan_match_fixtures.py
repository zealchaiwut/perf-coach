"""In-process fakes for the plan matcher (no DB, no HTTP)."""
from datetime import date

from backend import models as m


class P:
    def __init__(self, id, d, name, run_subtype=None, minutes=None, session_type="run", status="planned"):
        self.id, self.planned_date, self.name = id, d, name
        self.session_type, self.status = session_type, status
        self.structure = (
            {"duration_minutes": minutes, "run_subtype": run_subtype} if session_type == "run" else None
        )
        self.matched_workout_id = None
        self.match_swapped = False
        self.updated_at = None
        self.user_id = "u"


class W:
    def __init__(self, id, d, name, workout_type="run", run_subtype=None, seconds=3600):
        self.id, self.workout_date, self.name = id, d, name
        self.workout_type, self.run_subtype, self.duration_seconds = workout_type, run_subtype, seconds


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, planned, workouts):
        self.p, self.w = planned, workouts

    def query(self, model):
        return _Q(self.p if model is m.PlannedSession else self.w)

    def get(self, model, pk):
        return next((w for w in self.w if w.id == pk), None)

    def commit(self):
        pass


def run(planned, workouts, today, monkeypatch, **kw):
    from backend.services import plan_matching as pm
    monkeypatch.setattr(pm, "today_bangkok", lambda: today)
    monkeypatch.setattr(
        "backend.services.plan_match_apply.apply_planned_session_to_workout", lambda *a, **k: {}
    )
    monkeypatch.setattr("backend.services.plan_match_apply.after_match_side_effects", lambda *a, **k: None)
    return pm.reconcile_user(FakeSession(planned, workouts), "00000000-0000-0000-0000-000000000001", **kw)


def week_30_nov():
    """The real 30 Nov – 6 Dec 2026 data from issue #2050."""
    d = lambda n: date(2026, 11, 30 + n) if n < 1 else date(2026, 12, n)  # noqa: E731
    plans = [
        P("mon-str", date(2026, 11, 30), "Strength A · lower", session_type="strength"),
        P("tue-int", date(2026, 12, 1), "Intervals 6 × 800 m", "interval", 50),
        P("wed-easy", date(2026, 12, 2), "Easy 45 min", "easy", 45),
        P("fri-int", date(2026, 12, 4), "Intervals 10 × 1:30", "interval", 50),
        P("sat-easy", date(2026, 12, 5), "Easy 45 min", "easy", 45),
        P("sun-long", date(2026, 12, 6), "Long run 20 km", "longrun", 120),
    ]
    works = [
        W("tue-str", date(2026, 12, 1), "Morning Workout", "strength", seconds=3000),
        W("wed-run", date(2026, 12, 2), "Evening Run", "run", "easy", 2700),
        W("fri-int", date(2026, 12, 4), "Intervals 10 × 1:30", "run", "interval", 3000),
        W("sun-tempo", date(2026, 12, 6), "Tempo 6 × 6 mins", "run", "tempo", 3600),
    ]
    return plans, works
