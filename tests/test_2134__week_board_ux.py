"""Issue #2134 — week board UX: quiet drafts, Keep all + Undo, rest days, source icons."""
import pathlib
import uuid
from datetime import date

from backend.services import week_draft as wd

ROOT = pathlib.Path(__file__).resolve().parent.parent
SC = (ROOT / "frontend/js/lib/session-card.js").read_text()
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()
TOOLBAR = (ROOT / "frontend/js/lib/v2-sync-toolbar.js").read_text()
WS = date(2026, 12, 14)  # Monday


def test_draft_actions_hidden_until_hover_or_focus_and_always_on_touch():
    assert ".sc--draft .sc-actions{display:none}" in CSS
    assert ".sc--draft:hover .sc-actions" in CSS and ".sc--draft:focus-within .sc-actions" in CSS
    assert "@media (hover:none){.sc--draft .sc-actions{display:flex}}" in CSS


def test_keep_all_in_toolbar_with_undo_toast():
    assert 'id="v3-draft-keep-all"' in BOARD
    assert "undoToast(" in BOARD and "revert-drafts" in BOARD and ">Undo<" in BOARD
    assert "confirm(" not in BOARD and "alert(" not in BOARD


def test_subtitle_wraps_arrows_left():
    assert "overflow-wrap: anywhere" in CSS
    assert "order: -1" in CSS


def test_rules_row_counts_drafts_separately():
    assert "' of 2 strength kept'" in BOARD and "' drafted'" in BOARD


def test_source_icons_only_with_tooltip():
    assert "sc-src-i" in SC
    assert 'title="' in SC
    assert "'✓ ' : ''" not in SC  # no text ticks on the card


def test_strava_pill_uses_canonical_status():
    assert "p.sync_state === 'needs_signin'" in TOOLBAR and "p.status_reason" in TOOLBAR


def _days(specs):
    return {s["planned_date"].weekday(): s for s in specs}


def test_drafter_skips_preferred_rest_day():
    # Fri (4) is a preferred rest day; default roles would otherwise draft an easy run there.
    specs = wd.draft_week(WS, phase="build", training_tss=250, rest_days=[4])
    fri = _days(specs)[4]
    assert fri["session_type"] == "rest"


def test_drafter_without_rest_days_unchanged():
    specs = wd.draft_week(WS, phase="build", training_tss=250)
    assert len(specs) == 7


def test_revert_week_drafts_roundtrip():
    class Row:
        def __init__(self):
            self.id = uuid.uuid4(); self.plan_source = "mine"; self.status = "planned"; self.user_id = 1

    row = Row()

    class Q:
        def filter(self, *a): return self
        def first(self): return row

    class DB:
        def query(self, *a): return Q()
        def flush(self): pass

    assert wd.revert_week_drafts(DB(), 1, [str(row.id), "bad"]) == 1
    assert row.plan_source == "draft" and row.status == "draft"
