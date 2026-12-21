"""#2266 Week board / Home actions animate at once and save in the background.
In-process (TestClient serves pages, /api/* seeded): no live HTTP. The seeded handler blocks on a threading
gate so the animation class can be observed BEFORE the response; a forced 500 must revert and offer Retry."""
import importlib.util
import re
import sys
import time
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parent
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOME = _load("e2e_l_conftest_2266", TESTS / "e2e_sprint_l" / "conftest.py")
DID = "d-opt-1"
DATE = "2026-12-15"


def draft_item():
    return {"planned_id": DID, "id": DID, "planned_date": DATE, "date": DATE, "date_label": "Tue 15 Dec", "name": "Easy 40 draft",
            "kind": "run", "status": "draft", "state": "draft", "plan_source": "draft", "duration_min": 40, "tss": 40,
            "estimated_tss": 40, "tss_label": "40 TSS"}


class Seed(HOME.HomeSeed):
    def __init__(self, fail=False):
        super().__init__()
        self.fail = fail
        self.held = []
        self.hits = []

    def api(self, method, path, query, body):
        if path == "/api/plan/revamp-week":
            st, d = super().api(method, path, query, body)
            d["board"]["drafts"] = [draft_item()]
            d["board"]["draft_tss"] = 40
            return st, d
        if method in ("POST", "DELETE", "PATCH") and "/api/plan" in path or path.startswith("/api/planned-sessions/"):
            if method != "GET":
                self.hits.append((method, path))
                return (500, {"detail": "boom"}) if self.fail else (200, {"ok": True, "accepted": 1, "ids": [DID]})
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


def open_board(browser, client, fail):
    seed = Seed(fail)
    ctx, st = H.make_context(browser, client, seed)
    page = ctx.new_page()

    def hold(route):  # throttled network: park every write until the test releases it
        seed.held.append(route)

    page.route(re.compile(r"/api/(plan/(weeks|drafts)|planned-sessions/)[^?]*$"), lambda r: hold(r) if r.request.method != "GET" else r.fallback())
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector('.sc[data-sc-state="draft"]', timeout=8000)
    return ctx, page, seed


def release(page, seed):
    page.wait_for_function("true")
    for r in list(seed.held):
        r.fallback()
    seed.held.clear()


def keep(page):
    page.evaluate("window.__x=1")
    page.locator('.sc[data-sc-state="draft"]').first.hover()
    page.evaluate("""() => window.V2PlanWeekCardMenu && 0""")


def test_keep_all_animates_before_response_and_settles(browser, client):
    ctx, page, seed = open_board(browser, client, fail=False)
    try:
        page.click("#v2-week-more")
        page.click("#v3-draft-accept-all")
        page.wait_for_selector(".sc.opt-keep", timeout=3000)  # AC: class appears before the response
        assert seed.held or not seed.hits
        assert page.locator("#v2-week-more").count() == 1
        release(page, seed)
        page.wait_for_function("!document.querySelector('.opt-inflight')", timeout=5000)
    finally:
        ctx.close()


def test_forced_500_reverts_and_offers_retry(browser, client):
    ctx, page, seed = open_board(browser, client, fail=True)
    try:
        page.click("#v2-week-more")
        page.click("#v3-draft-accept-all")
        page.wait_for_selector(".sc.opt-keep", timeout=3000)
        release(page, seed)
        page.wait_for_function("!document.querySelector('.sc.opt-keep')", timeout=5000)
        page.wait_for_selector("#v2-toast-action.is-visible .v2-toast-action-btn", timeout=3000)
        assert page.inner_text(".v2-toast-action-btn") == "Retry"
    finally:
        ctx.close()


def test_discard_draft_card_shrinks_at_once(browser, client):
    ctx, page, seed = open_board(browser, client, fail=False)
    try:
        page.click("#v2-week-more")
        page.click("#v3-draft-discard")
        page.wait_for_selector(".sc.opt-fadeout", timeout=3000)
        assert seed.held or not seed.hits
        release(page, seed)
    finally:
        ctx.close()


def test_reduced_motion_adds_no_animation_class(browser, client):
    seed = Seed(False)
    ctx, st = H.make_context(browser, client, seed)
    page = ctx.new_page()
    page.emulate_media(reduced_motion="reduce")
    try:
        page.goto(H.ORIGIN + "/v2/training/plan")
        page.wait_for_selector('.sc[data-sc-state="draft"]', timeout=8000)
        assert page.evaluate("window.OptimisticUI.reduced()") is True
        page.evaluate("""() => { var d = document.createElement('div'); d.id='cu'; d.textContent='1'; document.body.appendChild(d);
          window.OptimisticUI.countUp(d, 9, 1); }""")
        assert page.inner_text("#cu") == "9"  # instant
    finally:
        release(page, seed)
        ctx.close()


def test_static_shape():
    js = (ROOT / "frontend/js/lib/optimistic.js").read_text()
    css = (ROOT / "frontend/css/optimistic.css").read_text()
    assert "prefers-reduced-motion" in css and "opt-shake" in css and "opt-inflight" in css
    assert "Retry" in js and "300" in js
    board = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
    for w in ("window.prompt", "alert(", "confirm("):
        assert w not in board
