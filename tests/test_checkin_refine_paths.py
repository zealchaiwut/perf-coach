"""#2288 U-4: check-in drafts Python first, AI refinement only on request. In-process, no live HTTP."""
import uuid
from datetime import date
from unittest.mock import MagicMock

from backend.services import checkin_next_week as cnw
from backend.services import refine_week_draft as rwd
from backend.services import week_draft as wd

UID = uuid.uuid4()
WS = date(2026, 12, 21)


def _wire(monkeypatch, queue):
    monkeypatch.setattr(cnw, "next_week_start", lambda row: WS)
    monkeypatch.setattr(cnw, "week_has_kept_or_done", lambda db, u, ws: False)
    monkeypatch.setattr(cnw, "inputs_from_row", lambda row: {})
    monkeypatch.setattr(wd, "discard_week_drafts", lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(wd, "apply_draft", lambda *a, **k: calls.append("draft"))
    monkeypatch.setattr(rwd, "request_refinement", lambda *a, **k: (calls.append("refine"), queue)[1])
    return calls


def test_checked_drafts_python_then_queues_refinement(monkeypatch):
    calls = _wire(monkeypatch, {"proposal_id": "p1", "status": "pending"})
    out = cnw.complete_and_draft(MagicMock(), UID, MagicMock(), refine=True)
    assert calls == ["draft", "refine"]  # Python first, then the queue
    assert out["drafted"] is True
    assert out["refinement"] == {"queued": True, "proposal_id": "p1", "status": "pending"}


def test_unchecked_never_queues(monkeypatch):
    calls = _wire(monkeypatch, {})
    out = cnw.complete_and_draft(MagicMock(), UID, MagicMock())
    assert calls == ["draft"]
    assert "refinement" not in out


def test_refine_disabled_or_limited_keeps_python_draft(monkeypatch):
    calls = _wire(monkeypatch, {})
    def boom(*a, **k): raise rwd.RefineDisabled("off")
    monkeypatch.setattr(rwd, "request_refinement", boom)
    out = cnw.complete_and_draft(MagicMock(), UID, MagicMock(), refine=True)
    assert out["drafted"] is True and out["refinement"] == {"queued": False, "reason": "disabled"}
    def lim(*a, **k): raise rwd.RefineLimit(4)
    monkeypatch.setattr(rwd, "request_refinement", lim)
    assert cnw.complete_and_draft(MagicMock(), UID, MagicMock(), refine=True)["refinement"]["reason"] == "limit"


def test_remembered_checkbox_persisted():
    db = MagicMock()
    row = MagicMock(phase={"x": 1})
    db.get.return_value = row
    cnw.remember_refine_checked(db, UID, True)
    assert row.phase == {"x": 1, "ai_refine_checked": True}
