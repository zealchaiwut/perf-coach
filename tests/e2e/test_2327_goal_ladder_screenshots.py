"""#2327 Playwright (in-process, no live HTTP): Goal ladder v2 on Performance › Season, setup + active states (board 21b)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-22/sprint-y-2327"
BQ = {"available": True, "year": 2031, "age": 43, "age_group": "40-44", "category": "men", "standard_sec": 11100, "standard": "3:05",
      "margin_sec": 317, "margin": "5:17", "margin_prev": 287, "margin_next": 347, "aim_sec": 10783, "aim": "2:59:43", "pace": "4:16/km", "race_day": "2031-04-21"}
SETUP = {"years": [2027, 2028, 2029, 2030, 2031, 2032], "default_year": 2031, "races": [{"id": "r1", "name": "Osaka Marathon", "date": "2027-02-28"}],
         "bq": BQ, "time": {"valid": True, "sec": 14340, "text": "3:59:00", "prev": "3:58:00", "next": "4:00:00", "pace": "5:40/km"}, "profile_link": "/settings"}


def ck(key, label, now, need, pct, kind, text, met=False):
    return {"key": key, "label": label, "now": now, "need": need, "pct": pct, "met": met, "status": {"kind": kind, "text": text}}


BOARD = {"nodes": [{"kind": "now", "pill": "4:35", "title": "Now", "sub": "race estimate"},
                   {"kind": "current", "pill": "sub-4:00", "title": "Sub-4:00", "sub": "Sydney · 29 Aug"},
                   {"kind": "later", "pill": "3:45", "title": "3:45", "sub": "2028"},
                   {"kind": "later", "pill": "2:59:43", "title": "BQ 2:59:43", "sub": "Boston 2031"}],
         "goal_title": "Boston qualifier (2:59:43)", "sub": "3 steps from your estimate · the current step’s checkpoints update from your data",
         "current": {"title": "Sub-4:00 at Sydney · 29 Aug", "met": 1, "of": 4, "met_text": "1 of 4 met",
                     "checkpoints": [ck("half", "Half-marathon equivalent", "2:06:41", "≤ 1:51", 35, "progress", "in progress"),
                                     ck("ctl", "CTL", "41", "60–70", 68, "met", "✓ met 1 Dec", True),
                                     ck("longest", "Longest run (km)", "25 km", "32 km", 78, "by", "by Aug"),
                                     ck("mp", "Marathon-pace work (km)", "no data", "12 km", 0, "idle", "not started")]}}


class Seed(base.S):
    def __init__(self, active):
        super().__init__()
        self.active = active
        self.puts_goal = []

    def api(self, method, path, query, body):
        if path == "/api/goal-ladder/preview":
            return 200, {"bq": BQ, "time": SETUP["time"]}
        if path == "/api/goal-ladder":
            if method == "PUT":
                self.puts_goal.append(body)
                self.active = True
            if self.active:
                return 200, {"goal": {"type": "bq"}, "board": BOARD, "setup": SETUP, "bq_available": True, "steps": [], "current_index": 1}
            return 200, {"goal": None, "bq_available": True, "setup": SETUP}
        return super().api(method, path, query, body)


def open_season(browser, client, active):
    seed = Seed(active)
    ctx, st = H.make_context(browser, client, seed, width=1440, height=1300)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season")
    return ctx, page, seed


def test_setup_and_create(browser, client):
    ctx, page, seed = open_season(browser, client, False)
    try:
        page.wait_for_selector(".v3-gl-tile", timeout=10000)
        page.add_style_tag(content="*{animation:none!important;transition:none!important}")
        assert page.locator(".v3-gl-tile").count() == 3 and page.locator("#v3-goal-ladder form").count() == 0
        assert "2:59:43" in page.locator("#v3-gl-calc").inner_text() and "4:16/km" in page.locator("#v3-gl-calc").inner_text()
        OUT.mkdir(parents=True, exist_ok=True)
        page.locator("#v3-goal-ladder").screenshot(path=str(OUT / "goal-ladder-setup-1440.png"))
        page.click("#v3-gl-create")
        page.wait_for_selector(".v3-gl-node", timeout=10000)
        assert seed.puts_goal and '"type": "bq"' in seed.puts_goal[0].replace('":"', '": "')
        assert page.locator(".v3-gl-node").count() == 4 and page.locator(".v3-gl-node.current").count() == 1
        t = page.locator("#v3-goal-ladder").inner_text()
        for s in ("Sub-4:00 at Sydney", "1 of 4 met", "✓ met 1 Dec", "by Aug", "not started", "in progress", "Edit steps", "Change goal"):
            assert s in t, s
        page.locator("#v3-goal-ladder").screenshot(path=str(OUT / "goal-ladder-active-1440.png"))
    finally:
        ctx.close()
