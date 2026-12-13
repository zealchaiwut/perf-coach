"""#2134 TestClient tests: accept-drafts, revert-drafts, draft-week with rest_days. In-process, fake DB, no live HTTP."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.auth import resolve_user
from backend.main import app
from backend.routers import v3_season
from backend.services import week_draft as wd

WS = "2026-12-14"  # Monday
UID = uuid.uuid4()


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return list(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class FakeDB:
    def __init__(self, drafts=None):
        self.drafts = drafts or []
        self.added, self.deleted = [], []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __call__(self, *a, **k):  # stands in for Session(engine)
        return self

    def query(self, model):
        name = getattr(model, "__name__", "")
        return FakeQuery(self.drafts if name == "PlannedSession" else [])

    def get(self, *a):
        return None

    def add(self, row):
        self.added.append(row)

    def delete(self, row):
        self.deleted.append(row)

    def flush(self):
        pass

    def commit(self):
        pass


def _row(source="draft", status="draft"):
    return SimpleNamespace(id=uuid.uuid4(), plan_source=source, status=status, user_id=UID, import_batch_id=None)


@pytest.fixture
def client():
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_active=True, is_admin=False)
    yield TestClient(app)
    app.dependency_overrides.pop(resolve_user, None)


def test_accept_drafts_keeps_all_and_returns_ids_for_undo(client, monkeypatch):
    rows = [_row(), _row()]
    monkeypatch.setattr("backend.main.Session", FakeDB(rows))
    r = client.post("/api/plan/weeks/%s/accept-drafts" % WS)
    assert r.status_code == 200
    body = r.json()
    assert body["accepted"] == 2 and body["ids"] == [str(x.id) for x in rows]
    assert all(x.plan_source == "mine" and x.status == "planned" for x in rows)


def test_revert_drafts_puts_kept_rows_back_and_ignores_bad_ids(client, monkeypatch):
    kept = _row("mine", "planned")
    monkeypatch.setattr("backend.main.Session", FakeDB([kept]))
    r = client.post("/api/plan/weeks/%s/revert-drafts" % WS, json={"ids": [str(kept.id), "not-a-uuid"]})
    assert r.status_code == 200 and r.json()["reverted"] == 1
    assert kept.plan_source == "draft" and kept.status == "draft"


def test_accept_then_revert_roundtrip(client, monkeypatch):
    rows = [_row(), _row()]
    monkeypatch.setattr("backend.main.Session", FakeDB(rows))
    ids = client.post("/api/plan/weeks/%s/accept-drafts" % WS).json()["ids"]
    assert all(x.plan_source == "mine" for x in rows)
    for rid, row in zip(ids, rows):  # fake query returns the first row, so revert one id at a time
        monkeypatch.setattr("backend.main.Session", FakeDB([row]))
        assert client.post("/api/plan/weeks/%s/revert-drafts" % WS, json={"ids": [rid]}).json()["reverted"] == 1
    assert all(x.plan_source == "draft" and x.status == "draft" for x in rows)


def test_accept_drafts_bad_week_422(client):
    assert client.post("/api/plan/weeks/nope/accept-drafts").status_code == 422


def _patch_preview(monkeypatch, rest_days):
    monkeypatch.setattr(wd, "settings_from_row", lambda row: {})
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "build", "training_tss": 250, "target_tss": 250})
    import backend.services.training_prefs as tp
    monkeypatch.setattr(tp, "active_dict", lambda db, uid: {"payload": {"rest_days": rest_days}})


def test_draft_week_endpoint_rest_day_gets_no_draft(client, monkeypatch):
    _patch_preview(monkeypatch, [4])  # Friday
    db = FakeDB()
    monkeypatch.setattr(v3_season, "Session", db)
    r = client.post("/api/week-draft", json={"week": WS})
    assert r.status_code == 200, r.text
    fri = [s for s in r.json()["sessions"] if s["planned_date"] == "2026-12-18"]
    assert fri and all(s["session_type"] == "rest" for s in fri)
    # persisted rows: the rest day is a rest row, never a run/strength draft
    by_date = {x.planned_date: x for x in db.added}
    assert by_date[date(2026, 12, 18)].session_type == "rest"
    assert any(x.session_type != "rest" for x in db.added)


def test_draft_week_endpoint_today_rest_day_gets_no_draft(client, monkeypatch):
    # Mon 14 Dec is both "today" and the preferred rest day: even an easy session is not drafted.
    _patch_preview(monkeypatch, [0])
    monkeypatch.setattr(v3_season, "Session", FakeDB())
    r = client.post("/api/week-draft", json={"week": WS})
    mon = [s for s in r.json()["sessions"] if s["planned_date"] == "2026-12-14"]
    assert mon and all(s["session_type"] == "rest" for s in mon), mon


def test_draft_week_pure_rest_days_never_get_sessions():
    for rest in ([0], [4], [0, 6], [2, 4]):
        specs = wd.draft_week(date(2026, 12, 14), phase="build", training_tss=250, rest_days=rest)
        for s in specs:
            if s["planned_date"].weekday() in rest and s["session_type"] != "rest":
                # only a hard run that fits nowhere else may sit on a rest day, and it must say why
                assert s["session_type"] == "run" and "rest day" in (s.get("notes") or ""), (rest, s)
        assert all(s["session_type"] not in ("strength", "plyo") for s in specs if s["planned_date"].weekday() in rest)
