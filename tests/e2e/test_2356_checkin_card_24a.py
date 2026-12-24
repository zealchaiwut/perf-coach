"""#2356 Playwright (in-process, no live HTTP): Home Daily check-in card as board 24a, at 1440, 1024 and 390 px.
Every /api call is answered by the Seed below; the card view comes from the real backend owner (weight_plan.card_view).
Test data only. Screenshots go to docs/revamp/qa/2026-12-24/sprint-bb-2356."""
import copy
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("k_conftest_2356", TESTS / "e2e_sprint_k" / "conftest.py")
_k = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_k)

from backend.services import weight_plan as wp  # noqa: E402
from backend.services.body_log import seven_day_avg  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-24/sprint-bb-2356"
TODAY = date(2026, 12, 24)
ITEMS = [("exercise", "Exercise", "8.4 km run", True), ("calories", "Ate enough", "to match training", False),
         ("protein", "Protein", "every meal", False), ("sleep", "Sleep", "7 hours or more", False)]


def phases(kind):
    if kind == "Hold":
        return [{"kind": "Hold", "start": "2026-12-20", "end": "2027-01-03", "start_kg": 90.0, "target_kg": 90.0, "reason": "Travel and recovery"},
                {"kind": "Lose", "start": "2027-01-04", "end": "2027-02-07", "start_kg": 90.0, "target_kg": 88.5, "reason": "Osaka build"},
                {"kind": "Hold", "start": "2027-02-08", "end": "2027-02-28", "start_kg": 88.5, "target_kg": 88.5, "reason": "Taper"},
                {"kind": "Lose", "start": "2027-03-01", "end": "2027-07-20", "start_kg": 88.5, "target_kg": 80.0, "reason": "Off-season"}]
    return [{"kind": "Lose", "start": "2026-12-20", "end": "2027-02-07", "start_kg": 90.0, "target_kg": 88.5, "reason": None},
            {"kind": "Hold", "start": "2027-02-08", "end": "2027-02-28", "start_kg": 88.5, "target_kg": 88.5, "reason": "Taper"}]


class Seed(_k.HomeSeed):
    def __init__(self, kind="Hold", n_weights=12, with_plan=True, steps=None, weekly_due=True):
        super().__init__()
        self.kind, self.with_plan, self.steps, self.due = kind, with_plan, steps, weekly_due
        self.rows = [(TODAY - timedelta(days=i), 90.4 + (i % 3) * 0.2) for i in range(n_weights)]
        self.done = {"exercise"}
        self.fail_ticks = False
        self.calls = []
        self.items = [k for k, *_ in ITEMS]

    def plan(self):
        if not self.with_plan:
            return None
        return {"target_id": "t1", "long_goal_kg": 80.0, "speed_kg_wk": 0.4, "speeds": [0.25, 0.4, 0.5], "phases": phases(self.kind),
                "next_step": {"target_kg": 88.5, "end": "2027-02-07", "kg_done": 0.8, "kg_to_go": 1.1},
                "reach_labels": {"0.25": "1 Sep 2027", "0.4": "20 Jul 2027", "0.5": "15 Jun 2027"}}

    def basics(self):
        wk = [(TODAY - timedelta(days=TODAY.weekday()) + timedelta(days=i)) for i in range(7)]
        items = [{"key": k, "label": l, "text": l, "note": n, "done": k in self.done, "auto": k == "exercise" and k in self.done and False,
                  "week": [{"date": d.isoformat(), "done": k in self.done and d == TODAY, "today": d == TODAY} for d in wk]}
                 for k, l, n, _ in ITEMS if k in self.items]
        plan = self.plan()
        view = wp.card_view(plan, self.rows, TODAY, seven_day_avg)
        view["avg_7d_kg"] = 90.4
        view["done_count"] = sum(1 for i in items if i["done"])
        view["item_count"] = len(items)
        return {"date": TODAY.isoformat(), "weight_kg": 90.4 if self.rows else None, "feet": 0, "steps": self.steps,
                "fields": {"weight_kg": {"label": "Weight (kg)", "min": 30, "max": 250, "decimals": 1}},
                "weight_plan": plan, "card_view": view, "message": "7-day average 90.4 kg. Steady is the goal." if plan else None,
                "checklist": {"items": items, "available": [{"key": k, "label": l} for k, l, *_ in ITEMS], "max_items": 4, "week": []}}

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["checkin"] = {"daily_basics": self.basics(), "weekly": {},
                            "card": {"steps_label": None if self.steps is None else f"{self.steps:,}", "weekly_due": self.due,
                                     "weekly_href": "/v2/performance/check-in"}}
            return 200, d
        if path == "/api/body-log" and method == "PATCH":
            b = json.loads(body)
            self.calls.append(b)
            if "ticks" in b:
                if self.fail_ticks:
                    return 500, {"detail": "boom"}
                for k, v in b["ticks"].items():
                    (self.done.add if v else self.done.discard)(k)
            if "weight_kg" in b:
                self.rows.insert(0, (TODAY, b["weight_kg"]))
            if "checkin_items" in b:
                self.items = b["checkin_items"]
            return 200, self.basics()
        if path.startswith("/api/weight-targets/") and method == "PATCH":
            self.calls.append(json.loads(body))
            return 200, {"id": "t1"}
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


def open_home(browser, client, seed, width=1440):
    ctx, st = H.make_context(browser, client, seed, width=width, height=1000)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#checkin [data-ck-tile]", timeout=10000)
    return ctx, page, st


def shot(page, name, width):
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_function("getComputedStyle(document.getElementById('checkin')).opacity === '1'", timeout=5000)
    page.wait_for_timeout(900)
    page.locator("#checkin").screenshot(path=str(OUT / f"{name}-{width}.png"))


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_hold_lose_few_noplan_screens(browser, client, width):
    for name, seed in (("hold", Seed("Hold")), ("lose", Seed("Lose")), ("few-weights", Seed("Hold", n_weights=2)),
                       ("no-plan", Seed(with_plan=False))):
        ctx, page, st = open_home(browser, client, seed, width)
        try:
            card = page.locator("#checkin")
            assert page.locator("#checkin [data-ck-tile]").count() == 4
            if name == "hold":
                assert "Hold at about 90 kg" in card.inner_text() and card.locator(".h4-ph .now").count() == 1
                assert card.locator("svg.h4-chart circle.h4-dot").count() == 12
            if name == "lose":
                assert "Next step: 88.5 kg by 7 Feb" in card.inner_text()
            if name == "few-weights":
                assert card.locator("[data-ck-few]").count() == 1 and card.locator("svg.h4-chart circle.h4-dot").count() == 2 and card.locator("polyline.h4-avg").count() == 0
            if name == "no-plan":
                assert card.locator("[data-ck-plan-edit]").count() == 0
            assert "no watch data" not in card.inner_text() and card.locator("[data-ck-steps]").count() == 0
            assert "Weight 7-day avg" not in page.locator("#week").inner_text()
            assert not H.real_errors(st)
            shot(page, name, width)
        finally:
            ctx.close()


def test_edit_plan_inside_card_with_goal_date(browser, client):
    ctx, page, st = open_home(browser, client, Seed("Lose"))
    try:
        page.click("[data-ck-plan-edit]")
        txt = page.locator("#checkin").inner_text()
        assert "weight plan" in txt.lower()
        assert "Save plan" in txt and "Cancel" in txt and "20 Jul 2027" in txt
        page.click('[data-ck-speed="0.5"]')
        assert "15 Jun 2027" in page.locator("[data-ck-reach]").inner_text()
        shot(page, "edit-plan", 1440)
        page.click("[data-ck-plan-cancel]")
        page.wait_for_selector("#checkin [data-ck-tile]")
    finally:
        ctx.close()


def test_ticks_and_weight_without_reload_then_survive_reload(browser, client):
    seed = Seed("Hold")
    ctx, page, st = open_home(browser, client, seed)
    try:
        nav = []
        page.on("framenavigated", lambda f: nav.append(f.url))
        for k in ("calories", "protein", "sleep"):
            page.click(f'[data-ck-tile="{k}"]')
            assert page.locator(f'[data-ck-tile="{k}"]').get_attribute("aria-pressed") == "true"  # shown at once
        page.click('[data-ck-step="0.1"]')
        page.wait_for_selector("[data-ck-status=weight_kg].h4-st2--saved", timeout=4000)
        assert seed.calls[-1] == {"weight_kg": 90.5}
        assert nav == [], "no page reload"
        page.reload()
        page.wait_for_selector("#checkin [data-ck-tile]")
        assert page.locator('#checkin [data-ck-tile][aria-pressed="true"]').count() == 4
        page.click('[data-ck-tile="protein"]')  # second tap clears
        page.wait_for_function("document.querySelector('[data-ck-tile=protein]').getAttribute('aria-pressed')==='false'")
    finally:
        ctx.close()


def test_failed_tick_goes_back(browser, client):
    seed = Seed("Hold")
    seed.fail_ticks = True
    ctx, page, st = open_home(browser, client, seed)
    try:
        page.click('[data-ck-tile="protein"]')
        page.wait_for_function("document.querySelector('[data-ck-tile=protein]').getAttribute('aria-pressed')==='false'")
    finally:
        ctx.close()


def test_steps_shown_only_with_watch_data_and_weekly_line(browser, client):
    ctx, page, st = open_home(browser, client, Seed("Hold", steps=8214))
    try:
        assert "8,214" in page.locator("[data-ck-steps]").inner_text()
        assert page.locator("[data-ck-weekly]").count() == 1
    finally:
        ctx.close()
    ctx, page, st = open_home(browser, client, Seed("Hold", weekly_due=False))
    try:
        assert page.locator("[data-ck-weekly]").count() == 0
    finally:
        ctx.close()
