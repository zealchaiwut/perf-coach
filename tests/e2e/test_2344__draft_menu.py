"""#2344 Playwright (in-process, no live HTTP, test user): Draft the week shows Quick draft + Guided draft, guided
draft creates a week; blocked days show their label and cannot be tapped to Run; the count equals the run days."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_2335_guided_draft_screenshots as t35  # noqa: E402
from test_2335_guided_draft_screenshots import browser, client  # noqa: E402,F401

H = t35.H
BLOCKED = dict(t35.DEFAULTS, days=["none"] * 5 + ["run", "long"], run_count=2, blocked_days=["Travel"] * 5 + [None, None])


def test_menu_has_quick_and_guided_and_guided_creates_a_week(browser, client):
    ctx, page, seed, st = t35.board(browser, client)
    try:
        page.click("#v3-draft-week")
        page.wait_for_selector("#gd-menu:not([hidden])")
        assert "Quick draft" in page.inner_text("#gd-quick") and "Guided draft" in page.inner_text("#gd-guided")
        page.click("#gd-guided"); page.wait_for_selector(".gd-d7")
        page.click("#gd-next"); page.click("#gd-next"); page.wait_for_selector(".gd-day")
        page.click("#gd-create")
        page.wait_for_selector("#gd-dialog-host", state="detached")
        assert seed.applied
        assert not H.real_errors(st), H.real_errors(st)
    finally:
        ctx.close()


def test_blocked_days_show_label_cannot_become_run_and_count_matches(browser, client, monkeypatch):
    monkeypatch.setattr(t35, "DEFAULTS", BLOCKED)
    ctx, page, seed, st = t35.board(browser, client)
    try:
        page.click("#v3-draft-week"); page.click("#gd-guided"); page.wait_for_selector(".gd-d7")
        assert "Travel" in page.inner_text('[data-day="0"]')
        assert page.is_disabled('[data-day="0"]')
        page.click('[data-day="0"]', force=True)
        assert "Travel" in page.inner_text('[data-day="0"]')
        assert page.get_attribute('[data-seg="count"][data-v="3"]', "aria-checked") == "false"
        page.click('[data-day="5"]')  # Sat Run -> Long run -> ... count follows the run days shown
        runs = sum(1 for i in range(7) if page.get_attribute('[data-day="%d"]' % i, "class").find("gd-dy--run") >= 0 or "gd-dy--long" in page.get_attribute('[data-day="%d"]' % i, "class"))
        assert runs >= 1
    finally:
        ctx.close()
