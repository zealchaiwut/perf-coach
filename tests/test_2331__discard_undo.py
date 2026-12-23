"""#2331: Discard drafts returns the drafts, Undo restores them exactly, auto-draft leaves a discarded week alone."""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.auth import resolve_user
from backend.main import app
from backend.services import week_draft as wd

WS = "2026-12-21"
UID = uuid.uuid4()


class Q:
    def __init__(self, rows): self.rows = rows
    def filter(self, *a, **k): return self
    def all(self): return list(self.rows)
    def first(self): return self.rows[0] if self.rows else None
    def count(self): return len(self.rows)


class DB:
    def __init__(self, drafts=None, discarded=False):
        self.drafts, self.added, self.deleted = drafts or [], [], []
        self.marker = SimpleNamespace() if discarded else None
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __call__(self, *a, **k): return self
    def query(self, model):
        return Q(self.drafts if getattr(model, "__name__", "") == "PlannedSession" else [])
    def get(self, model, key):
        return self.marker if getattr(model, "__name__", "") == "WeekDraftDiscard" else None
    def add(self, row):
        self.added.append(row)
        if type(row).__name__ == "WeekDraftDiscard": self.marker = row
    def delete(self, row):
        self.deleted.append(row)
        if row is self.marker: self.marker = None
    def flush(self): pass
    def commit(self): pass


def _draft(day):
    return SimpleNamespace(id=uuid.uuid4(), user_id=UID, planned_date=day, session_type="run", name="Tempo T1",
                           structure={"run_subtype": "tempo"}, session_v2={"kind": "run", "sections": []},
                           notes="quality", plan_source="draft", status="draft", import_batch_id=None,
                           skip_reason=None, short_reason=None, count_as_done=False)


@pytest.fixture
def client():
    app.dependency_overrides[resolve_user] = lambda: SimpleNamespace(id=UID, is_active=True, is_admin=False)
    yield TestClient(app)
    app.dependency_overrides.pop(resolve_user, None)


def test_discard_returns_snapshot_and_restore_brings_same_rows_back(client, monkeypatch):
    rows = [_draft(date(2026, 12, 24)), _draft(date(2026, 12, 26))]
    db = DB(rows)
    monkeypatch.setattr("backend.main.Session", db)
    r = client.delete(f"/api/plan/weeks/{WS}/drafts")
    assert r.status_code == 200
    body = r.json()
    assert body["discarded"] == 2 and [d["id"] for d in body["drafts"]] == [str(x.id) for x in rows]
    assert db.deleted == rows and db.marker is not None  # marker written

    db2 = DB()
    db2.marker = db.marker
    monkeypatch.setattr("backend.main.Session", db2)
    r2 = client.post(f"/api/plan/weeks/{WS}/restore-drafts", json={"drafts": body["drafts"]})
    assert r2.status_code == 200 and r2.json()["restored"] == 2
    made = [x for x in db2.added if type(x).__name__ == "PlannedSession"]
    assert [str(x.id) for x in made] == [str(x.id) for x in rows]
    assert [x.planned_date for x in made] == [x.planned_date for x in rows]
    assert [x.structure for x in made] == [x.structure for x in rows]
    assert all(x.plan_source == "draft" and x.status == "draft" and x.user_id == UID for x in made)
    assert db2.marker is None  # undo lifts the marker


def test_restore_ignores_other_weeks_and_bad_ids(client, monkeypatch):
    db = DB()
    monkeypatch.setattr("backend.main.Session", db)
    bad = [{"id": "nope", "planned_date": "2026-12-24"},
           {"id": str(uuid.uuid4()), "planned_date": "2027-01-20", "session_type": "run"}]
    assert client.post(f"/api/plan/weeks/{WS}/restore-drafts", json={"drafts": bad}).json()["restored"] == 0


def test_ensure_week_drafted_does_not_refill_discarded_week(monkeypatch):
    called = []
    monkeypatch.setattr(wd, "week_from_applied", lambda *a, **k: {"phase": "build"})
    monkeypatch.setattr(wd, "apply_draft", lambda *a, **k: called.append(1))
    assert wd.ensure_week_drafted(DB(discarded=True), UID, date(2026, 12, 21)) is False
    assert not called
    assert wd.ensure_week_drafted(DB(discarded=False), UID, date(2026, 12, 21)) is True and called


def test_auto_draft_skips_discarded_week(monkeypatch):
    called = []
    monkeypatch.setattr(wd, "apply_draft", lambda *a, **k: called.append(1))
    assert wd.auto_draft_empty_weeks(DB(discarded=True), UID, today=date(2026, 12, 23)) == []
    assert not called
