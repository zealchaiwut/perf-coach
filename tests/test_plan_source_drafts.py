"""Issue #2049 (A-1): plan source model coach / draft / mine."""
import importlib.util
import pathlib
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.services import plan_match_payload as pmp
from backend.services.coach_week_import import apply_coach_week_import
from backend.services.v3_load_plan import merge_v3_settings
from backend.services.week_draft import (
    accept_draft_row,
    draft_week,
    persist_draft,
)

_MIG = pathlib.Path("alembic/versions/c480d333e3a2_plan_source_three_way.py")


def _migration():
    import sys

    saved = sys.modules.pop("helpers", None)
    sys.path.insert(0, "alembic")
    try:
        spec = importlib.util.spec_from_file_location("mig_c480", _MIG)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove("alembic")
        sys.modules.pop("helpers", None)
        if saved is not None:
            sys.modules["helpers"] = saved
    return m


def _specs():
    return draft_week(date(2026, 12, 14), phase="build", training_tss=303, settings=merge_v3_settings({}), races=[])


def test_week_draft_specs_are_draft_source():
    assert all(s["plan_source"] == "draft" for s in _specs())


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return list(self.rows)


class _Db:
    def __init__(self, rows=()):
        self.rows, self.added, self.deleted = list(rows), [], []

    def query(self, *_):
        return _Q(self.rows)

    def add(self, r):
        self.added.append(r)

    def delete(self, r):
        self.deleted.append(r)

    def flush(self):
        pass


def test_persist_draft_writes_drafts_never_replaces_coach_or_mine():
    coach = SimpleNamespace(planned_date=date(2026, 12, 15), plan_source="coach", matched_workout_id=None, status="planned")
    mine = SimpleNamespace(planned_date=date(2026, 12, 16), plan_source="mine", matched_workout_id=None, status="planned")
    old_draft = SimpleNamespace(planned_date=date(2026, 12, 17), plan_source="draft", matched_workout_id=None, status="draft")
    db = _Db([coach, mine, old_draft])
    persist_draft(db, uuid4(), _specs())
    assert coach not in db.deleted and mine not in db.deleted
    assert old_draft in db.deleted
    assert db.added
    assert all(r.plan_source == "draft" and r.status == "draft" for r in db.added)
    assert not {date(2026, 12, 15), date(2026, 12, 16)} & {r.planned_date for r in db.added}


def test_accept_moves_and_becomes_mine():
    row = SimpleNamespace(plan_source="draft", status="draft", planned_date=date(2026, 12, 14), import_batch_id=None)
    accept_draft_row(row, date(2026, 12, 16))
    assert (row.plan_source, row.status, row.planned_date) == ("mine", "planned", date(2026, 12, 16))


def test_accept_keeps_coach_when_from_import():
    row = SimpleNamespace(plan_source="draft", status="draft", planned_date=date(2026, 12, 14), import_batch_id="b1")
    accept_draft_row(row)
    assert row.plan_source == "coach" and row.status == "planned"


def test_accept_rejects_non_draft():
    with pytest.raises(ValueError):
        accept_draft_row(SimpleNamespace(plan_source="mine", status="planned", planned_date=date(2026, 12, 14)))


def test_no_locked_label():
    assert pmp.who_label(kind="run", source="coach", status="planned") == "COACH"
    assert "LOCKED" not in pmp.who_label(kind="run", source="coach", status="planned")
    assert pmp.who_label(kind="run", source="draft", status="draft") == "DRAFT"


def test_import_rows_stamped_coach_with_batch():
    db = _Db()
    apply_coach_week_import(
        db,
        uuid4(),
        week_start=date(2026, 12, 7),
        rows=[{"planned_date": "2026-12-08", "session_type": "run", "name": "Easy", "structure": {"distance_km": 8}}],
        today=date(2026, 12, 6),
    )
    assert db.added[0].plan_source == "coach" and db.added[0].import_batch_id


def test_migration_shape_keeps_imports_and_drafts_week_draft_rows():
    m = _migration()
    assert m._is_import_shape("run", {"duration_minutes": 45, "distance_km": None, "run_subtype": "easy"})
    assert m._is_import_shape("rest", None)
    # week_draft rows (7-13 Dec) have no distance_km key
    assert not m._is_import_shape("run", {"target_tss": 70, "duration_minutes": 60, "run_subtype": "interval"})
    assert not m._is_import_shape("rest", {"target_tss": 0, "duration_minutes": 0})
    assert not m._is_import_shape("strength", {"blocks": []})


def test_status_draft_filter_applied_to_planned_queries():
    import re

    bad = []
    for p in pathlib.Path("backend").rglob("*.py"):
        if p.name in ("week_draft.py", "plan_draft.py", "coach_week_import.py", "revamp_week_board.py", "revamp_planned_editor.py"):
            continue
        for m in re.finditer(r"query\(PlannedSession\)\s*\.filter\((.{0,60})", p.read_text(), re.S):
            # #2214: an explicit include_drafts opt-in keeps the draft filter as its default branch
            # #2239: status == "planned" also excludes drafts
            if 'status != "draft"' not in m.group(1) and "include_drafts else PlannedSession" not in m.group(1) and 'status == "planned"' not in m.group(1) + p.read_text()[m.end():m.end()+120]:
                bad.append(str(p))
    assert not bad
