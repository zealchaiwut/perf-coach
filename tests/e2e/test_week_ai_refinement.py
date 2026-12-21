"""#2287 U-3 AC: with a stubbed proposal the compare drawer matches board 20c; accept one, accept all,
keep Python and the outdated state all behave. In-process (no live HTTP)."""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOME = _load("e2e_l_conftest_2287", TESTS / "e2e_sprint_l" / "conftest.py")


def change(i, linked=False):
    ids = [f"c{i}a", f"c{i}b"] if linked else [f"c{i}a"]
    return {"id": ids[0], "member_ids": ids, "kind": "day_swap" if linked else "pick", "group_id": "g1" if linked else None,
            "title": "Day swap" if linked else f"Tempo {i}", "kind_line": "Move" if linked else "Variant",
            "python": "tempo", "ai": "cruise", "reason": "Hard days closer than 48 h" if linked else "Fresher legs",
            "result": "week 340 TSS · in band", "decision": "pending"}


class Seed(HOME.HomeSeed):
    def __init__(self, state="ready"):
        super().__init__()
        self.state, self.calls = state, []
        self.changes = [change(1), change(2), change(3, linked=True)]

    def proposal(self):
        return {"week_start": H.WS, "state": self.state, "proposal_id": "p1", "changes": self.changes if self.state == "ready" else [],
                "dropped": 2, "used": 2, "max": 4, "left": 2, "enabled": True, "checked": False}

    def api(self, method, path, query, body):
        if path == "/api/week-draft/proposal":
            return 200, self.proposal()
        m = re.fullmatch(r"/api/week-draft/proposal/p1/(accept|keep)", path)
        if m:
            ids = (json.loads(body or "{}") or {}).get("item_ids")
            self.calls.append((m.group(1), ids))
            gone = {i for c in self.changes for i in c["member_ids"]} if ids is None else set(ids)
            self.changes = [c for c in self.changes if c["id"] not in gone]
            if not self.changes:
                self.state = "none"
            return 200, {"ok": True}
        return super().api(method, path, query, body)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:
            pytest.skip("chromium not installed: %s" % exc)
        yield b
        b.close()


@pytest.fixture(scope="module")
def client():
    return H.authed_client()


def open_board(browser, client, state="ready"):
    seed = Seed(state)
    ctx, _ = H.make_context(browser, client, seed)
    page = ctx.new_page()
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector(".rf-notice", timeout=8000)
    return ctx, page, seed


def test_ready_notice_and_drawer_match_board_20c(browser, client):
    ctx, page, seed = open_board(browser, client)
    try:
        assert "AI refinement ready · 3 changes" in page.inner_text(".rf-notice")
        assert page.locator('.rf-notice [data-rf="review"]').count() == 1
        assert page.locator('.rf-notice [data-rf="dismiss"]').count() == 1
        assert page.locator("#v3-refine-check").count() == 1
        page.click("#v2-week-more")
        assert "2 of 4 left" in page.inner_text("#v3-refine-now")
        page.click('[data-rf="review"]')
        page.wait_for_selector("#rf-drawer")
        assert page.locator("[data-rf-change]").count() == 3
        first = page.locator("[data-rf-change]").first
        assert "PYTHON" in first.inner_text() and "AI" in first.inner_text()
        assert "✨ Fresher legs" in first.inner_text()
        assert "week 340 TSS · in band" in first.inner_text()
        assert "linked" in page.locator("[data-rf-change]").nth(2).inner_text()
        assert "2 suggestions dropped" in page.inner_text("#rf-drawer")
        assert "Accept all (3)" in page.inner_text("#rf-drawer")
        assert page.locator("[data-rf-keep-all]").count() == 1
    finally:
        ctx.close()


def test_accept_one_change(browser, client):
    ctx, page, seed = open_board(browser, client)
    try:
        page.click('[data-rf="review"]')
        page.locator("[data-rf-change] [data-rf-accept]").first.click()
        page.wait_for_function("document.querySelectorAll('[data-rf-change]').length === 2")
        assert seed.calls == [("accept", ["c1a"])]
    finally:
        ctx.close()


def test_linked_group_accepted_as_one_change(browser, client):
    ctx, page, seed = open_board(browser, client)
    try:
        page.click('[data-rf="review"]')
        page.locator("[data-rf-change]").nth(2).locator("[data-rf-accept]").click()
        page.wait_for_function("document.querySelectorAll('[data-rf-change]').length === 2")
        assert seed.calls == [("accept", ["c3a", "c3b"])]
    finally:
        ctx.close()


def test_accept_all_and_keep_python(browser, client):
    ctx, page, seed = open_board(browser, client)
    try:
        page.click('[data-rf="review"]')
        page.click("[data-rf-accept-all]")
        page.wait_for_selector("#rf-drawer", state="detached")
        assert seed.calls == [("accept", None)]
    finally:
        ctx.close()
    ctx, page, seed = open_board(browser, client)
    try:
        page.click('[data-rf="review"]')
        page.locator("[data-rf-change] [data-rf-keep]").first.click()
        page.wait_for_function("document.querySelectorAll('[data-rf-change]').length === 2")
        page.click("[data-rf-keep-all]")
        page.wait_for_selector("#rf-drawer", state="detached")
        assert seed.calls == [("keep", ["c1a"]), ("keep", None)]
    finally:
        ctx.close()


def test_outdated_state_offers_refine_again(browser, client):
    ctx, page, seed = open_board(browser, client, state="outdated")
    try:
        txt = page.inner_text(".rf-notice")
        assert "Outdated" in txt and "Refine again" in txt
        assert page.locator("#rf-drawer").count() == 0
    finally:
        ctx.close()


def test_refining_and_failed_states(browser, client):
    for st, frag in (("refining", "Refining with AI"), ("failed", "Retry")):
        ctx, page, seed = open_board(browser, client, state=st)
        try:
            assert frag in page.inner_text(".rf-notice")
        finally:
            ctx.close()
