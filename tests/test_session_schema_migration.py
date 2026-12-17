"""#2097 — legacy -> schema 2 migration + report (in-memory SQLite, no live DB)."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from backend.services.session_schema_migration import migrate
from backend.models import PlannedSession, Workout, WorkoutExercise, WorkoutTemplate


@compiles(JSONB, "sqlite")
def _jsonb(t, c, **kw):
    return "JSON"


TODAY = date(2026, 12, 10)


@pytest.fixture()
def db():
    from backend.models import Base
    from sqlalchemy import event
    eng = create_engine("sqlite://")

    @event.listens_for(eng, "connect")
    def _fns(conn, _):  # Postgres server defaults used by the models
        conn.create_function("now", 0, lambda: "2026-12-10 00:00:00")
        conn.create_function("gen_random_uuid", 0, lambda: uuid.uuid4().hex)
    tables = [m.__table__ for m in (PlannedSession, Workout, WorkoutExercise, WorkoutTemplate)]
    try:
        Base.metadata.create_all(eng, tables=tables)
    except Exception as e:  # pragma: no cover - PG-only DDL
        pytest.skip(f"cannot build schema on sqlite: {e}")
    with Session(eng) as s:
        yield s


def _uid():
    return uuid.uuid4()


def test_migration_converts_and_reports(db):
    u = _uid()
    db.add_all([
        PlannedSession(user_id=u, planned_date=TODAY - timedelta(days=3), session_type="strength",
                       structure={"exercises": [{"name": "Squat", "sets": [{"kg": 60, "reps": 5}]}]}),
        PlannedSession(user_id=u, planned_date=TODAY - timedelta(days=2), session_type="rest"),
        PlannedSession(user_id=u, planned_date=TODAY - timedelta(weeks=20), session_type="strength",
                       structure={"exercises": [{"name": "Old"}]}),
        WorkoutTemplate(user_id=u, name="T", exercises=[{"name": "Row", "sets": 3, "reps": 8}]),
    ])
    w = Workout(user_id=u, workout_date=TODAY - timedelta(days=1), name="Notes only",
                workout_type="strength", remarks="felt good")
    db.add(w); db.flush()
    w2 = Workout(user_id=u, workout_date=TODAY - timedelta(days=1), name="Lift", workout_type="strength")
    db.add(w2); db.flush()
    db.add(WorkoutExercise(workout_id=w2.id, name="Bench", sets_json='[{"kg": 50, "reps": 5}]'))
    db.commit()

    rep = migrate(db, today=TODAY)
    assert rep["converted"] == {"planned_sessions": 1, "workouts": 2, "workout_templates": 1}
    reasons = [s["reason"] for s in rep["skipped"]]
    assert any("rest day" in r for r in reasons)
    assert rep["skipped_count"] == len(rep["skipped"]) == 1  # 20-week-old row is out of window

    notes_only = db.get(Workout, w.id).session_v2
    assert notes_only["sections"] == [] and notes_only["notes"] == "felt good"
    assert db.get(Workout, w2.id).session_v2["sections"][0]["exercises"][0]["name"] == "Bench"

    again = migrate(db, today=TODAY)
    assert again["converted"] == {"planned_sessions": 0, "workouts": 0, "workout_templates": 0}


def test_unconvertible_rows_are_listed_not_raised(db):
    u = _uid()
    db.add(PlannedSession(user_id=u, planned_date=TODAY, session_type="strength",
                          structure={"exercises": ["garbage"]}))
    db.commit()
    rep = migrate(db, today=TODAY)
    assert rep["converted"]["planned_sessions"] == 0
    assert rep["skipped"][0]["table"] == "planned_sessions" and rep["skipped"][0]["reason"]


def test_dry_run_changes_nothing(db):
    u = _uid()
    ps = PlannedSession(user_id=u, planned_date=TODAY, session_type="strength",
                        structure={"exercises": [{"name": "A", "sets": [{"reps": 3}]}]})
    db.add(ps); db.commit()
    assert migrate(db, today=TODAY, dry_run=True)["converted"]["planned_sessions"] == 1
    db.expire_all()
    assert db.get(PlannedSession, ps.id).session_v2 is None
