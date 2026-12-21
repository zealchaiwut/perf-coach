"""Issue #2134 — week board UX: quiet drafts, Keep all + Undo, rest days, source icons."""
import pathlib
from datetime import date

from backend.services import week_draft as wd

ROOT = pathlib.Path(__file__).resolve().parent.parent
SC = (ROOT / "frontend/js/lib/session-card.js").read_text()
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
CSS = (ROOT / "frontend/css/v3.css").read_text()
TOOLBAR = (ROOT / "frontend/js/lib/v2-sync-toolbar.js").read_text()
WS = date(2026, 12, 14)  # Monday


def test_draft_actions_always_on_touch():
    # hover/hidden behaviour is asserted in tests/e2e_sprint_g/test_2134_draft_actions.py; touch cannot be hovered
    assert "@media (hover:none){.sc--draft .sc-actions{display:flex}}" in CSS


def test_subtitle_wraps_arrows_left():
    assert "overflow-wrap: anywhere" in CSS
    # #2223: both arrows sit left of the title in markup; no order trick needed
    assert ".wk-nav .wk-ib { flex: 0 0 auto; }" in CSS


def test_rules_row_counts_drafts_separately():
    checks = (ROOT / "backend/services/week_checks.py").read_text()  # #2279: the text is built by the check-line owner
    assert 'of {strength_target} strength' in checks and ' drafted' in checks and "data.checks" in BOARD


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
    # #2271: a quality day may double (run first, gym after), so count days, not sessions
    assert len(_days(specs)) == 7
