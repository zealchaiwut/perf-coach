"""Seeded in-memory SQLite database for timing tests that must run without Postgres (#2128).

Compiles the Postgres-only column types to JSON on the sqlite dialect, drops
Postgres server defaults while creating the tables (restored afterwards), and seeds
a user, a planned week and an exercise pool.
"""
import re
import uuid
from datetime import date, timedelta

from sqlalchemy import DateTime, DefaultClause, create_engine, event, text
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _jsonb(t, c, **k):
    return "JSON"


@compiles(ARRAY, "sqlite")
def _array(t, c, **k):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint(t, c, **k):
    return "INTEGER"  # so BIGINT primary keys autoincrement


def make_engine():
    from backend.models import Base

    saved = []
    for t in Base.metadata.tables.values():
        for col in t.columns:
            sd = col.server_default
            if sd is None:
                continue
            txt = str(getattr(getattr(sd, "arg", None), "text", getattr(sd, "arg", "")))
            if isinstance(col.type, DateTime):
                new = DefaultClause(text("CURRENT_TIMESTAMP"))
            elif "gen_random_uuid" in txt:
                new = DefaultClause(text("(lower(hex(randomblob(16))))"))  # 32 hex chars, as UUID stores on sqlite
            elif "::" in txt or "(" in txt:
                new = None  # Postgres-only expression (casts, gen_random_uuid())
            else:
                continue
            saved.append((col, sd))
            col.server_default = new
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    try:
        Base.metadata.create_all(eng)
    finally:
        for col, sd in saved:
            col.server_default = sd

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _pg_casts(conn, cursor, statement, parameters, context, executemany):
        # raw Postgres SQL in services (x::int, now()) -> SQLite
        return re.sub(r"::\w+", "", statement), parameters

    return eng


def seed(eng, uid: uuid.UUID, monday: date, n_exercises: int = 150):
    from backend.models import PlanExercise, PlannedSession, User

    with Session(eng) as s:
        s.add(User(id=uid, name="t2128", is_active=True))
        for i in range(n_exercises):
            s.add(PlanExercise(id=uuid.uuid4(), name="Exercise %03d" % i, groups=["legs" if i % 2 else "core"],
                               focus_tags=["strength"], body_parts=[], tss_weight=1.0, default_sets=3, default_reps="8", active=True))
        for d, name, typ in ((0, "Light strength", "strength"), (3, "Afternoon Workout", "strength"), (2, "Easy run", "run")):
            s.add(PlannedSession(id=uuid.uuid4(), user_id=uid, planned_date=monday + timedelta(days=d), session_type=typ,
                                 name=name, status="planned", structure={"exercises": [{"name": "Exercise 001", "sets": 3, "reps": "8"}]},
                                 plan_source="coach"))
        s.commit()
