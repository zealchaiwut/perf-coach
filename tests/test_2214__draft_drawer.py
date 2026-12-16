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
        assert 'data-sd-act="%s"' % act in foot
    assert "chip('Draft'" in VIEW


def test_keep_and_discard_use_existing_endpoints_with_inline_confirm():
    assert "/api/plan/drafts/" in DRAWER and "/accept" in DRAWER
    i = DRAWER.index("name === 'discard'")
    assert "V2InlineConfirm.ask" in DRAWER[i:i + 400]
    assert "confirm(" not in DRAWER[i:i + 800]


def test_failure_shows_reason_retry_and_logs_session_id():
    assert "data-sd-act=\"retry\"" in DRAWER
    assert "console.error('[session-drawer] load failed'" in DRAWER
    assert "session: c.plannedId || c.workoutId" in DRAWER
    assert not re.search(r"failed\('Could not load session\.'\)", DRAWER)


def test_bundle_rebuilt():
    assert "include_drafts=true" in BUNDLE and "data-sd-act=\"retry\"" in BUNDLE
