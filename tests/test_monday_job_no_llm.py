"""#2288 U-4: the Monday 00:05 auto-draft is Python only. No LLM, no refinement queued."""
import uuid
from datetime import date
from unittest.mock import MagicMock

import pytest

from backend.services import job_queue, llm, refine_week_draft as rwd, week_draft as wd


def test_monday_auto_draft_makes_no_llm_call_or_refinement(monkeypatch):
    def forbid(*a, **k):
        raise AssertionError("LLM / refinement used from the Monday job")
    for name in ("complete_structured", "complete", "get_or_generate"):
        if hasattr(llm, name):
            monkeypatch.setattr(llm, name, forbid)
    monkeypatch.setattr(rwd, "request_refinement", forbid)
    monkeypatch.setattr(rwd, "run_refinement", forbid)
    monkeypatch.setattr(job_queue, "enqueue", forbid)
    drafted = []
    monkeypatch.setattr(wd, "apply_draft", lambda db, uid, ws, **k: drafted.append(ws))
    import backend.services.checkin_next_week as cnw
    monkeypatch.setattr(cnw, "mark_defaults_drafted", lambda *a, **k: None)
    db = MagicMock()
    db.get.return_value = None  # no discard marker (#2331)
    db.query.return_value.filter.return_value.count.return_value = 0
    uid = uuid.uuid4()
    assert wd.auto_draft_empty_weeks(db, uid, today=date(2026, 12, 21)) == [date(2026, 12, 21)]
    assert drafted == [date(2026, 12, 21)]


def test_week_draft_module_does_not_import_refinement():
    import inspect
    src = inspect.getsource(wd)
    assert "refine_week_draft" not in src and "request_refinement" not in src
