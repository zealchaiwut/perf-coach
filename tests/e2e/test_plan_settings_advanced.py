"""#2280 Playwright (in-process): Plan settings Advanced at 1440 and 1024 px; every control round-trips."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import *  # noqa: E402,F401,F403

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-21/sprint-t-2280"
def _steps(ids, cur):
    return [{"id": i, "label": i, "status": "current" if i == cur else "next",
             "detail": {"id": i, "title": "Step " + i, "minutes": 55, "km": 9.5, "words": "Step " + i, "lines": ["Warm-up · 5:30/km"]}} for i in ids]


LADDERS = {"ladders": {}, "step_ids": {},
           "panel": {"rules": "", "banner": {"text": "We suggest T2 · I2 · R1 from your last 8 weeks", "sources": ["Threshold: 3 quality sessions"],
                                              "steps": {"threshold": "T2", "intervals": "I2", "race_pace": "R1"}},
                     "ladders": [{"title": "Threshold", "decision_chip": {"symbol": "…", "text": "waiting for phase", "kind": "wait"}, "slot": "threshold", "now_text": "T2 · Step T2", "next_text": "T3 · Step T3", "unconfirmed": True, "last": None,
                                  "steps": _steps(["T1", "T2", "T3"], "T2")},
                                 {"title": "Intervals", "decision_chip": {"symbol": "…", "text": "waiting for phase", "kind": "wait"}, "slot": "intervals", "now_text": "I2 · Step I2", "next_text": "I3 · Step I3", "unconfirmed": True, "last": None,
                                  "steps": _steps(["I1", "I2", "I3"], "I2")},
                                 {"title": "Race pace", "decision_chip": {"symbol": "…", "text": "waiting for phase", "kind": "wait"}, "slot": "race_pace", "now_text": "R1 · Step R1", "next_text": "R2 · Step R2", "unconfirmed": True, "last": None,
                                  "steps": _steps(["R1", "R2"], "R1")}]}}


class A(base.S):
    def __init__(self):
        super().__init__()
        self.ladder_posts = []

    def api(self, method, path, query, body):
        import json
        if path == "/api/plan/ladder-state":
            if method == "POST":
                self.ladder_posts.append(json.loads(body))
                return 200, {"source": "confirmed"}
            return 200, LADDERS
        return super().api(method, path, query, body)


def open_adv(browser, client, width):
    seed = A()
    ctx, st = H.make_context(browser, client, seed, width=width, height=1200)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season&settings=1")
    page.wait_for_selector("#v3-advanced", timeout=10000)
    page.wait_for_selector("#v3-ladders .v3-ql-row", timeout=10000)
    return ctx, page, seed, st


@pytest.mark.parametrize("width", [1440, 1024])
def test_advanced_screenshot_no_clipping(browser, client, width):
    ctx, page, seed, st = open_adv(browser, client, width)
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        page.locator("#v3-advanced").scroll_into_view_if_needed()
        page.screenshot(path=str(OUT / ("advanced-%d.png" % width)))
        assert page.evaluate(base.CLIP) == []
        assert page.locator(".v3-drawer-foot").is_visible()
    finally:
        ctx.close()


def test_controls_round_trip(browser, client):
    ctx, page, seed, st = open_adv(browser, client, 1440)
    try:
        page.locator('[data-step="v3-minrun"][data-dir="1"]').click()
        assert page.inner_text("#v3-minrun-lab") == "5 days"
        page.locator('[data-gym="1"]').click()
        assert "Str B" in page.inner_text('[data-day="1"]')
        page.locator('input[value="choose"]').check()
        page.locator('[data-qt="race_pace"]').click()
        page.locator('[data-switch="ai_refine_enabled"]').click()
        page.locator('#v3-ladders [data-slot="threshold"][data-lq-step="T3"]').click()
        page.locator("#v3-ladders [data-lq-set]").click()
        page.wait_for_timeout(300)
        assert {"slot": "threshold", "step": "T3"} in seed.ladder_posts
        page.locator("#v3-ladders [data-lq-confirm]").click()
        page.wait_for_timeout(300)
        assert {"slot": "intervals", "step": "I2"} in seed.ladder_posts
        page.locator("#v3-settings-apply").click()
        page.wait_for_timeout(600)
        p = seed.puts[0]
        assert p["min_run_days"] == 5 and p["gym_after_run_days"] == [1]
        assert p["quality_types"] == ["threshold", "intervals", "race_pace"] and p["ai_refine_enabled"] is True
    finally:
        ctx.close()
