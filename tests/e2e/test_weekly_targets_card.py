"""#2293 V-3 Playwright (in-process, no live HTTP): the Weekly targets card on Home and the Week board in a
base week (screenshots to docs/revamp/qa), hidden outside base weeks, and the Plan settings Base blocks
round-trip (confirm suggestion, stepper PATCH, Reset to suggestion, remove)."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("k_conftest_2293", TESTS / "e2e_sprint_k" / "conftest.py")
_k = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_k)
HomeSeed = _k.HomeSeed

pw = pytest.importorskip("playwright.sync_api")
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-22/sprint-v-2293"

CARD = {"week_start": "2026-12-14", "label": "Base", "week_no": 3, "weeks_total": 7, "kind": "build", "edited": False,
        "items": [
            {"key": "run_count", "label": "Runs", "done": 3, "target": 5, "suggested": 5, "pct": 60, "met": False},
            {"key": "z2_minutes", "label": "Z2 minutes", "done": 150, "target": 240, "suggested": 240, "pct": 63, "met": False},
            {"key": "strides_sessions", "label": "Strides", "done": 2, "target": 2, "suggested": 2, "pct": 100, "met": True},
            {"key": "strength_sessions", "label": "Strength", "done": 1, "target": 2, "suggested": 2, "pct": 50, "met": False},
            {"key": "km", "label": "km", "done": 31.5, "target": 50.0, "suggested": 50.0, "pct": 63, "met": False}],
        "intensity": {"z1": 93, "z2": 5, "z3": 2, "target": {"z1": 92, "z2": 6, "z3": 2}, "ok": True}}


class Seed(HomeSeed):
    def __init__(self, card=CARD):
        super().__init__()
        self.card, self.calls = card, []
        self.blocks = []
        self.suggestion = {"start_date": "2027-03-15", "end_date": "2027-05-09", "label": "Off-season", "after_race_id": None,
                           "race_name": "Osaka Marathon"}

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["week_strip"] = {"week_start": "2026-12-14", "range_label": "14 – 20 Dec", "done_tss": 107, "target_tss": 196, "km": 11.8,
                               "race_apart": None, "pct": 55, "key": [{"id": k, "label": k} for k in ("easy", "quality", "strength", "race")],
                               "days": [{"date": "2026-12-%02d" % (14 + i), "dow": n, "day": 14 + i, "today": i == 0, "sessions": []}
                                        for i, n in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))],
                               "weekly_targets": self.card}
            return 200, d
        if path == "/api/plan/revamp-week":
            _, d = super().api(method, path, query, body)
            d["weekly_targets"] = self.card
            return 200, d
        if path == "/api/base-blocks/suggestion":
            return 200, {"suggestion": self.suggestion}
        if path == "/api/base-blocks" and method == "GET":
            return 200, {"blocks": self.blocks}
        if path == "/api/base-blocks" and method == "POST":
            b = json.loads(body)
            self.calls.append(("POST", b))
            self.blocks = [{"id": "b1", "start_date": b["start_date"], "end_date": b["end_date"], "label": b["label"],
                            "targets": {}, "week_overrides": {}, "after_race_id": None}]
            self.suggestion = None
            return 201, self.blocks[0]
        if path.startswith("/api/base-blocks/b1/targets"):
            return 200, {"weeks": [{"kind": "build", "suggested": {"run_count": 5, "z2_minutes": 210, "strides_sessions": 2,
                                                                  "strength_sessions": 2, "km": None}}]}
        if path == "/api/base-blocks/b1" and method == "PATCH":
            b = json.loads(body)
            self.calls.append(("PATCH", b))
            self.blocks[0]["targets"] = b.get("targets", self.blocks[0]["targets"])
            return 200, self.blocks[0]
        if path == "/api/base-blocks/b1" and method == "DELETE":
            self.calls.append(("DELETE", None))
            self.blocks = []
            return 200, {"deleted": True}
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


def _open(browser, client, seed, url, wait):
    ctx, st = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + url)
    page.wait_for_selector(wait, timeout=10000)
    return ctx, page, st


def test_home_card_values_and_screenshot(browser, client):
    ctx, page, st = _open(browser, client, Seed(), "/v2/home", "#week [data-weekly-targets]")
    try:
        card = page.locator("#week [data-weekly-targets]")
        assert card.locator('[data-wt="run_count"] .wt-v').inner_text() == "3 / 5"
        z2 = card.locator('[data-wt="z2_minutes"]')
        assert "150" in z2.inner_text() and "240" in z2.inner_text()
        assert z2.locator("[role=progressbar]").get_attribute("aria-valuenow") == "63"
        assert "2" in card.locator('[data-wt="strides_sessions"]').inner_text()
        assert "92 / 6 / 2" in card.locator('[data-wt="intensity"]').inner_text()
        OUT.mkdir(parents=True, exist_ok=True)
        page.locator("#week").screenshot(path=str(OUT / "home-base-week.png"))
        assert not H.real_errors(st)
    finally:
        ctx.close()


def test_home_card_hidden_outside_base_week(browser, client):
    ctx, page, st = _open(browser, client, Seed(card=None), "/v2/home", "#week .h4-hrow")
    try:
        assert page.locator("[data-weekly-targets]").count() == 0
    finally:
        ctx.close()


def test_week_board_card_and_screenshot(browser, client):
    ctx, page, st = _open(browser, client, Seed(), "/v2/training/plan", "#v3-weekly-targets [data-weekly-targets]")
    try:
        assert "weekly targets" in page.locator("#v3-weekly-targets").inner_text().lower()
        assert "240" in page.locator('#v3-weekly-targets [data-wt="z2_minutes"]').inner_text()
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / "week-board-base-week.png"))
    finally:
        ctx.close()


def test_week_board_card_hidden_outside_base_week(browser, client):
    ctx, page, st = _open(browser, client, Seed(card=None), "/v2/training/plan", "#v2-plan-week-board")
    try:
        page.wait_for_timeout(500)
        assert page.locator("#v3-weekly-targets").is_hidden()
    finally:
        ctx.close()


def test_settings_base_blocks_round_trip(browser, client):
    seed = Seed()
    ctx, page, st = _open(browser, client, seed, "/v2/performance?tab=season&settings=1", "#v3-base-blocks [data-bb-suggest]")
    try:
        page.locator("[data-bb-confirm]").click()
        page.wait_for_selector("[data-bb-block]")
        assert seed.calls[0][0] == "POST" and seed.calls[0][1]["start_date"] == "2027-03-15"
        assert "suggested 210 min" in page.locator('[data-bb-row="z2_minutes"]').inner_text()
        page.locator('[data-bb-row="run_count"] [data-dir="1"]').click()
        page.wait_for_function("document.querySelector('[data-bb-row=run_count] b[id$=-lab]').textContent.startsWith('6')")
        assert seed.calls[1] == ("PATCH", {"targets": {"run_count": 6}})
        OUT.mkdir(parents=True, exist_ok=True)
        page.locator("#v3-base-blocks").screenshot(path=str(OUT / "settings-base-blocks.png"))
        page.locator("[data-bb-reset]").click()
        page.wait_for_function("document.querySelector('[data-bb-row=run_count] b[id$=-lab]').textContent.startsWith('5')")
        assert seed.calls[2] == ("PATCH", {"targets": {}, "week_overrides": {}})
        page.locator("[data-bb-remove]").click()
        page.wait_for_selector("[data-bb-empty]")
        assert seed.calls[3][0] == "DELETE"
    finally:
        ctx.close()
