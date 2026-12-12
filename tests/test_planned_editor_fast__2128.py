"""Issue #2128 — editor opens instantly: light library, no per-exercise rule evaluation."""
import time
import uuid
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app, engine
from sqlalchemy.orm import Session

client = TestClient(app)
_UID = uuid.uuid4()


def test_library_does_no_rule_evaluation_and_has_light_fields():
    from backend.services import revamp_planned_editor as m

    m.invalidate_exercise_library()
    with patch.object(m, "evaluate", side_effect=AssertionError("evaluate called")):
        with Session(engine) as db:
            rows = m.library_for_planned_editor(db)
    assert rows
    for k in ("name", "groups", "focus_tags", "default_sets", "default_reps", "default_load", "tss_weight", "race_week_safe"):
        assert k in rows[0]
    assert all("blocked" not in r and "block_reason" not in r for r in rows)


def test_library_endpoint_etag_and_timing(as_user):
    as_user(_UID)
    client.get("/api/exercises/library")  # warm
    t = time.perf_counter()
    r = client.get("/api/exercises/library")
    assert time.perf_counter() - t < 0.2
    assert r.status_code == 200 and r.headers["etag"]
    r2 = client.get("/api/exercises/library", headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304


# ── timing budgets on seeded data, no Postgres needed ────────────────────────
import sys  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture
def seeded_db(monkeypatch):
    """In-memory SQLite with the full schema and a seeded week; every module's `engine` is pointed at it."""
    from datetime import timedelta

    from tests._sqlite_seed__2128 import make_engine, seed

    eng = make_engine()
    uid = uuid.uuid4()
    monday = date.today() - timedelta(days=date.today().weekday())
    seed(eng, uid, monday)
    for name, mod in list(sys.modules.items()):
        if name.startswith("backend") and getattr(mod, "engine", None) is not None and hasattr(mod.engine, "dispose"):
            monkeypatch.setattr(mod, "engine", eng)
    from backend.services import revamp_planned_editor as m

    m.invalidate_exercise_library()
    yield eng, uid, monday
    m.invalidate_exercise_library()


def test_context_under_500ms_and_library_under_200ms_on_seeded_data(seeded_db, as_user):
    eng, uid, monday = seeded_db
    as_user(uid)
    t = time.perf_counter()
    lib = client.get("/api/exercises/library")
    assert time.perf_counter() - t < 0.2
    assert lib.status_code == 200 and len(lib.json()) == 150
    for d in (0, 3):  # Light strength Mon, Afternoon Workout Thu
        from datetime import timedelta

        t = time.perf_counter()
        r = client.get("/api/plan/revamp-planned-editor/context", params={"planned_date": (monday + timedelta(days=d)).isoformat()})
        dt = time.perf_counter() - t
        assert r.status_code == 200, r.text
        assert dt < 0.5, "context took %.3fs" % dt
        assert len(r.json()["library"]) == 150


def test_context_computes_week_target_phase_and_baseline_once(seeded_db, as_user):
    from backend.services import revamp_load_plan as lp
    from backend.services import revamp_planned_editor as m
    from backend.services import training_load as tl

    eng, uid, monday = seeded_db
    as_user(uid)
    counts = {"meta": 0, "base": 0}
    real_meta, real_base = lp.week_target_and_phase, tl.estimate_historical_pace_and_tss

    def meta(*a, **k):
        counts["meta"] += 1
        return real_meta(*a, **k)

    def base(*a, **k):
        counts["base"] += 1
        return real_base(*a, **k)

    with patch.object(m, "week_target_and_phase", meta), patch.object(lp, "week_target_and_phase", meta), \
            patch.object(tl, "estimate_historical_pace_and_tss", base):
        r = client.get("/api/plan/revamp-planned-editor/context", params={"planned_date": monday.isoformat()})
    assert r.status_code == 200, r.text
    assert counts["meta"] <= 1
    assert counts["base"] <= 1


def test_context_evaluates_rules_once_and_is_fast(seeded_db, as_user):
    from backend.services import revamp_planned_editor as m

    _eng, uid, monday = seeded_db
    as_user(uid)
    calls = []
    real = m.evaluate
    with patch.object(m, "evaluate", side_effect=lambda *a, **k: calls.append(1) or real(*a, **k)):
        t = time.perf_counter()
        r = client.get("/api/plan/revamp-planned-editor/context", params={"planned_date": monday.isoformat()})
        dt = time.perf_counter() - t
    assert r.status_code == 200
    assert len(calls) == 1
    assert dt < 0.5
    assert all("blocked" not in x for x in r.json()["library"])
