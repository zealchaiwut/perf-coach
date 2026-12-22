"""#2318 AC: Plan settings opens from More and from the gear; Show skipped is a legend chip, hidden with no skipped sessions."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import *  # noqa: E402,F401,F403

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-22/2318"


class W(base.S):
    def __init__(self, skipped):
        super().__init__()
        self.skipped, self.queries = skipped, []

    def board(self):
        b = super().board()
        b["skipped_count"] = self.skipped
        return b

    def api(self, method, path, query, body):
        if path == "/api/plan/revamp-week":
            self.queries.append((path, query))
        return super().api(method, path, query, body)


def open_board(browser, client, skipped):
    seed = W(skipped)
    ctx, st = H.make_context(browser, client, seed, width=1440, height=1000)
    page = ctx.new_page()
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector("#v2-week-more", timeout=10000)
    return ctx, page, seed


def test_plan_settings_from_more_and_no_show_skipped_in_menu(browser, client):
    ctx, page, _ = open_board(browser, client, 2)
    try:
        page.click("#v2-week-more")
        assert "Plan settings" in page.inner_text("#v2-week-menu")
        assert "Show skipped" not in page.inner_text("#v2-week-menu")
        page.click("#v2-plan-settings-menu")
        page.wait_for_selector('.v3-drawer[aria-label="Plan settings"]', timeout=10000)
    finally:
        ctx.close()


def test_plan_settings_from_gear(browser, client):
    ctx, page, _ = open_board(browser, client, 0)
    try:
        page.click("#v2-plan-settings-gear")
        page.wait_for_selector('.v3-drawer[aria-label="Plan settings"]', timeout=10000)
    finally:
        ctx.close()


def test_show_skipped_chip_works(browser, client):
    ctx, page, seed = open_board(browser, client, 2)
    try:
        chip = page.locator("#v2-show-skipped")
        assert "Show skipped (2)" in chip.inner_text()
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / "board.png"))
        chip.click()
        page.wait_for_function("document.querySelector('#v2-show-skipped') && document.querySelector('#v2-show-skipped').getAttribute('aria-pressed') === 'true'")
        assert any("include_skipped" in q[1] for q in seed.queries)
    finally:
        ctx.close()


def test_chip_hidden_without_skipped(browser, client):
    ctx, page, _ = open_board(browser, client, 0)
    try:
        assert page.locator("#v2-show-skipped").count() == 0
    finally:
        ctx.close()
