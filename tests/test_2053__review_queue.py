"""#2053 — review queue: reviewed_at + run date. In-process, no DB, no HTTP."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS
from uuid import uuid4

from fastapi.testclient import TestClient

import backend.main as m
from backend.main import app
from backend.models import Workout

TODAY = date(2026, 12, 6)


class _Q:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log
    def filter(self, *c):
        self.log.extend(str(x.compile(compile_kwargs={"literal_binds": True})) for x in c)
        return self
    def order_by(self, *o):
        self.log.extend("ORDER " + str(x) for x in o)
        return self
    def all(self):
        return self.rows
    def first(self):
        return self.rows[0] if self.rows else None


class _S:
    def __init__(self, rows=None, obj=None):
        self.rows, self.obj, self.log, self.committed = rows or [], obj, [], False
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def query(self, *ents):
        # #2185: Race queries (auto-link, race-by-workout) see no races; the
        # filter log is only kept for the workout query these tests assert on.
        if ents and getattr(ents[0], "__name__", "") == "Race":
            return _Q([], [])
        return _Q(self.rows, self.log)
    def get(self, model, pk): return self.obj
    def commit(self): self.committed = True


def _w(uid, d, **kw):
    base = dict(id=uuid4(), user_id=uid, workout_date=d, name="Easy run", workout_type="run",
                run_subtype="easy", distance_km=6.7, duration_seconds=2950, tss=49.6,
                session_effort=None, remarks=None, reviewed_at=None)
    base.update(kw)
    return NS(**base)


def _patch(monkeypatch, sess):
    monkeypatch.setattr(m, "Session", lambda *a, **k: sess)
    monkeypatch.setattr(m, "_today_bkk", lambda: TODAY)
    monkeypatch.setattr(m, "_plan_match_map", lambda s, ids: {})


def test_queue_filters_on_workout_date_and_reviewed_at_not_created_at(as_user, monkeypatch):
    uid = as_user(uuid4())
    sess = _S([_w(uid, date(2026, 12, 5))])
    _patch(monkeypatch, sess)
    r = TestClient(app).get("/api/workouts/review-queue")
    assert r.status_code == 200
    sql = " ".join(sess.log)
    assert "reviewed_at IS NULL" in sql
    assert "workout_date >= '2026-11-30'" in sql  # last 7 days incl. today (Bangkok)
    assert "workout_date <= '2026-12-06'" in sql
    assert "created_at >=" not in sql  # a re-sync must not refill the queue
    assert any(x.startswith("ORDER") and "workout_date" in x for x in sess.log)


def test_queue_item_shape_and_integer_nonnegative_tss(as_user, monkeypatch):
    uid = as_user(uuid4())
    sess = _S([_w(uid, date(2026, 12, 5)), _w(uid, date(2026, 12, 4), tss=-5.0), _w(uid, date(2026, 12, 3), tss=None)])
    _patch(monkeypatch, sess)
    items = TestClient(app).get("/api/workouts/review-queue").json()
    assert items[0]["date"] == "2026-12-05" and items[0]["km"] == 6.7
    assert items[0]["duration_seconds"] == 2950 and items[0]["tss"] == 50
    assert {"name", "type", "plan_match"} <= set(items[0])
    assert items[1]["tss"] == 0 and items[2]["tss"] is None


def test_empty_queue_is_empty_list(as_user, monkeypatch):
    as_user(uuid4())
    _patch(monkeypatch, _S([]))
    assert TestClient(app).get("/api/workouts/review-queue").json() == []


def test_review_without_rpe_sets_reviewed_at(as_user, monkeypatch):
    uid = as_user(uuid4())
    w = _w(uid, date(2026, 12, 5))
    sess = _S(obj=w)
    _patch(monkeypatch, sess)
    r = TestClient(app).post(f"/api/workouts/{w.id}/review")
    assert r.status_code == 200 and w.reviewed_at is not None and w.session_effort is None
    assert sess.committed


def test_review_other_users_workout_403_and_missing_404(as_user, monkeypatch):
    as_user(uuid4())
    _patch(monkeypatch, _S(obj=_w(uuid4(), TODAY)))
    c = TestClient(app)
    assert c.post(f"/api/workouts/{uuid4()}/review").status_code == 403
    _patch(monkeypatch, _S(obj=None))
    assert c.post(f"/api/workouts/{uuid4()}/review").status_code == 404
    assert c.post("/api/workouts/nope/review").status_code == 400


def test_model_has_reviewed_at_and_migration_backfills():
    assert Workout.__table__.c.reviewed_at.nullable
    import glob
    src = open(glob.glob("alembic/versions/*_workouts_reviewed_at.py")[0]).read()
    assert "2026-11-30" in src and "session_effort IS NOT NULL" in src and "column_exists" in src


def test_frontend_contract():
    js = open("frontend/js/v3-log-review.js").read()
    assert "/api/workouts/review-queue" in js and "/api/workouts/recent" not in js
    assert "slice(0, 1)" not in js
    assert "Could not save" in js and "Retry" in js and "Skip review" in js
    assert js.index("fmtDay(w.date") < js.index('" km')  # date first
