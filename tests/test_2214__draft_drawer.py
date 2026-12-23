"""#2214 — a draft opens in the shared session drawer (planned variant, Draft chip, Keep/Edit/Discard)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "backend/main.py").read_text(encoding="utf-8")
DRAWER = (ROOT / "frontend/js/v2-session-drawer.js").read_text(encoding="utf-8")
VIEW = (ROOT / "frontend/js/lib/session-drawer-view.js").read_text(encoding="utf-8")
BUNDLE = (ROOT / "frontend/js/home-bundle.js").read_text(encoding="utf-8")


def test_planned_list_can_include_drafts():
    assert "include_drafts: bool = Query(default=False)" in MAIN
    assert 'True if include_drafts else PlannedSession.status != "draft"' in MAIN


def test_drawer_requests_drafts():
    assert "include_drafts=true" in DRAWER


def test_draft_footer_has_keep_edit_discard_and_chip():
    foot = VIEW[VIEW.index("function footer"):]
    foot = foot[:foot.index("return '<div class=\"sd-foot\"><span class=\"sd-more\"")]
    for act in ("keep", "edit", "discard"):
        assert "'%s'" % act in foot or 'data-sd-act="%s"' % act in foot
    assert "chip('Draft'" in VIEW


def test_keep_and_discard_use_existing_endpoints_discard_acts_at_once_with_undo():
    # #2332: Discard acts at once and shows a toast with Undo (restore-drafts) instead of an inline confirm
    assert "/api/plan/drafts/" in DRAWER and "/accept" in DRAWER
    i = DRAWER.index("name === 'discard'")
    assert "discardNow(pid)" in DRAWER[i:i + 400] and "V2InlineConfirm" not in DRAWER[i:i + 400]
    assert "confirm(" not in DRAWER[i:i + 800] and "restore-drafts" in DRAWER


def test_failure_shows_reason_retry_and_logs_session_id():
    assert "data-sd-act=\"retry\"" in DRAWER
    assert "console.error('[session-drawer] load failed'" in DRAWER
    assert "session: c.plannedId || c.workoutId" in DRAWER
    assert not re.search(r"failed\('Could not load session\.'\)", DRAWER)


def test_bundle_rebuilt():
    assert "include_drafts=true" in BUNDLE and "data-sd-act=\"retry\"" in BUNDLE


# --- endpoint behaviour via TestClient (in-process, no DB) -------------------
class _Q:
    def __init__(self, log): self.log = log
    def filter(self, *conds):
        self.log.extend(str(c) for c in conds)
        return self
    def order_by(self, *a): return self
    def all(self): return []


class _Sess:
    def __init__(self, log): self.log = log
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def query(self, *a): return _Q(self.log)


def _filters(monkeypatch, as_user, qs):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    import backend.main as m
    from backend.services import plan_matching as pm
    log = []
    as_user(uuid4())
    monkeypatch.setattr(m, "Session", lambda *_a, **_k: _Sess(log))
    monkeypatch.setattr(pm, "unplanned_workout_ids", lambda *a, **k: set())
    res = TestClient(m.app).get("/api/planned-sessions?from=2026-12-19&to=2026-12-19" + qs)
    assert res.status_code == 200, res.text
    return " ".join(log)


def test_drafts_excluded_by_default(as_user, monkeypatch):
    assert "status !=" in _filters(monkeypatch, as_user, "")


def test_drafts_included_with_include_drafts(as_user, monkeypatch):
    assert "status !=" not in _filters(monkeypatch, as_user, "&include_drafts=true")
