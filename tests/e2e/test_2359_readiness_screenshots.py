"""#2359 Playwright (in-process, seeded API, no live HTTP): race readiness (24b), compare, Home ready block, add race with a red
warning and its three choices (24c), Races nearby with Set all / Undo / Dismiss, at 1440, 1024 and 390 px. The Season columns still end
on one line with the readiness row. Names and numbers are examples. Screenshots: docs/revamp/qa/2026-12-24/sprint-bb-2359/."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_2356_checkin_card_24a as k  # noqa: E402
import test_home_card_fill_2358 as hc  # noqa: E402
import test_season_22e_screenshots as e22  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

H = e22.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-24/sprint-bb-2359"
RID = "u0"


def chk(key, label, status, text, step=None):
    return {"key": key, "label": label, "status": status, "text": text, "value": None, "unit": None, "next_step": step}


READINESS = {"checks": [
    chk("fitness", "Fitness", "ready", "Projected 40, at least the 34 before Example Half."),
    chk("freshness", "Freshness", "ready", "Projected +6 the day before."),
    chk("long_runs", "Long runs", "watch", "Your plan stops at 21 km. The goal needs 30 km.", "Add a long run of 30 km."),
    chk("races_nearby", "Races nearby", "watch", "3 halves in January. The last is 28 days before.", "Run the nearer races at RPE 6 or lower."),
    chk("weather", "Weather", "ready", "Usually cool at the end of February.")],
    "verdict": "On the way", "verdict_key": "watch", "ready_count": 3, "counted": 5, "next_step": "Add a long run of 30 km.",
    "window": {"weeks": 10, "days_to_race": 50, "show": True}, "warnings": [], "reference_race": None}
CARD = {"race_id": RID, "race_name": "Example Marathon", "count": 3, "weeks": 8, "can_set_all": True, "can_undo": False,
        "text": "3 races in the 8 weeks before Example Marathon. Run them as long runs at RPE 6 or lower. Racing one hard can cost you a week of training.",
        "races": [{"id": "n1", "name": "Example Half 1", "date": "2027-01-03", "days_before": 56, "priority": "C", "planned_rpe": 8, "distance_km": 21.1},
                  {"id": "n2", "name": "Example Half 2", "date": "2027-01-17", "days_before": 42, "priority": "C", "planned_rpe": 8, "distance_km": 21.1},
                  {"id": "n3", "name": "Example Half 3", "date": "2027-01-31", "days_before": 28, "priority": "C", "planned_rpe": 7, "distance_km": 21.1}]}


def rec_row(key, label, a, b, verdict):
    return {"key": key, "label": label, "a": a, "b": b, "same": None if verdict is None else verdict == "about the same", "verdict": verdict}


COMPARE = {"this": {"race_id": "p1", "name": "Example Half", "date": "2026-12-06", "calculated_later": True},
           "other": {"race_id": "p7", "name": "Example Half", "date": "2025-06-01", "calculated_later": False},
           "rows": [rec_row("fitness", "Fitness", 38, 37, "about the same"), rec_row("freshness", "Freshness", 7, 3, "about the same"),
                    rec_row("avg_load_4w", "4-week average load", 280, 291, "about the same"), rec_row("longest_run_km", "Longest run", 22.7, 30, "different"),
                    rec_row("races_8w_count", "Races in the last 8 weeks", 1, 0, "different"), rec_row("avg_hr", "Average heart rate", 160, 168, "different"),
                    rec_row("temperature_c", "Temperature", None, None, None)],
           "summary": "The biggest difference on record is longest run: 22.7 against 30.", "biggest": "Longest run",
           "options": [{"id": "p7", "name": "Example Half", "date": "2025-06-01"}, {"id": "p2", "name": "Example 10K", "date": "2026-11-08"}]}
WARN = {"warnings": [{"rule": "marathon_before_a", "level": "red", "days": 35, "earlier_id": RID, "later_id": None,
                      "text": "Example Marathon is 35 days before This race, an A race. A marathon needs up to 8 weeks to recover from."}],
        "level": "red", "timeline": [{"id": RID, "name": "Example Marathon", "date": "2027-02-28", "priority": "A", "distance_km": 42.2, "days_after_previous": None},
                                      {"id": None, "name": "Example Half", "date": "2027-04-04", "priority": "A", "distance_km": 21.1, "days_after_previous": 35}],
        "choices": {"make_b": {"label": "Make it a B race", "priority": "B", "text": "Train through it. No time goal from your best shape."},
                    "easier": {"label": "Keep A, with an easier goal", "priority": "A", "goal_time_seconds": 7800, "text": "A slower goal that fits the shorter recovery.",
                               "recovery_offer": {"race_id": RID, "race_name": "Example Marathon", "recovery_days": 14, "text": "2 easier weeks after Example Marathon as recovery days."}},
                    "keep": {"label": "Keep A as it is", "priority": "A", "text": "The warning stays on the race."}}}
HOME_READY = {"race_id": RID, "race_name": "Example Marathon", "verdict": "On the way", "verdict_key": "watch", "ready_count": 3, "counted": 5,
              "next_step": "Add a long run of 30 km.", "href": "/v2/performance?tab=season&race=" + RID,
              "checks": [{"key": c["key"], "label": c["label"], "status": c["status"], "short": c["text"]} for c in READINESS["checks"]]}


class Seed(e22.Seed):
    def __init__(self, in_window=True):
        super().__init__()
        self.in_window, self.calls, self.card, self.dismissed, self.rpe = in_window, [], dict(CARD), False, 8

    def api(self, method, path, query, body):
        if path == "/api/v2/season/overview":
            s, d = super().api(method, path, query, body)
            return s, {**d, "race_warnings": {RID: {"level": "amber", "warnings": [{"rule": "many_races", "level": "amber", "text": "3 races in 8 weeks.", "later_id": RID}]}}}
        if path == f"/api/races/{RID}/readiness":
            r = json.loads(json.dumps(READINESS))
            r["window"]["show"] = self.in_window
            return 200, {"readiness": r}
        if path == f"/api/races/{RID}/nearby" and method == "GET":
            return 200, {"card": None if self.dismissed else self.card}
        if path.startswith(f"/api/races/{RID}/nearby/") and method == "POST":
            act = path.rsplit("/", 1)[1]
            self.calls.append(act)
            if act == "dismiss":
                self.dismissed = True
            if act == "set-all":
                self.card = {**CARD, "can_undo": True, "can_set_all": False}
            if act == "undo":
                self.card = dict(CARD)
            return 200, {"ok": True}
        if path.endswith("/compare"):
            return 200, COMPARE
        if path == "/api/race-warnings" and method == "POST":
            return 200, WARN
        if path.endswith("/readiness-record"):
            return 200, {"ask_temperature": True, "result": {}}
        if path.endswith("/result-temperature"):
            self.calls.append(("temp", json.loads(body)))
            return 200, {"ok": True}
        return super().api(method, path, query, body)


def open_season(browser, client, width, seed=None):
    seed = seed or Seed()
    ctx, st = H.make_context(browser, client, seed, width=width, height=1500)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season")
    page.evaluate("sessionStorage.clear()")
    page.reload()
    page.wait_for_selector("#v3-races", timeout=10000)
    page.add_style_tag(content="*{animation:none!important;transition:none!important}")
    return ctx, page, seed, st


def shot(page, name, width):
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / f"{name}-{width}.png"), full_page=True)


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_readiness_row_full_list_and_nearby(browser, client, width):
    ctx, page, seed, st = open_season(browser, client, width)
    try:
        page.wait_for_selector("[data-readiness-row]", timeout=10000)
        assert page.locator("[data-readiness-row] .v3-rd-tile").count() == 5
        txt = page.locator("[data-readiness-row]").inner_text()
        assert "On the way" in txt and "3 of 5 ready" in txt and "Add a long run of 30 km." in txt
        page.wait_for_selector("[data-nearby-card]")
        assert page.locator("[data-race-mark]").count() >= 1 and "Watch" in page.locator("[data-race-mark]").first.inner_text()  # mark has a word
        shot(page, "readiness", width)
        page.click("[data-readiness-row]")  # tap opens the full list
        page.wait_for_selector(".v3-rd-list")
        assert page.locator(".v3-rd-li").count() == 5
        shot(page, "readiness-full", width)
        page.click("[data-rd-compare]")
        page.wait_for_selector(".v3-cmp")
        assert page.locator(".v3-cmp-diff").count() == 3 and "not saved" in page.locator(".v3-cmp").inner_text()
        assert page.locator("[data-cmp-pick] option").count() == 2
        shot(page, "compare", width)
        assert st["errors"] == [] or all("favicon" in e for e in st["errors"]), st["errors"]
    finally:
        ctx.close()


def test_not_in_window_shows_no_row(browser, client):
    ctx, page, seed, st = open_season(browser, client, 1440, Seed(in_window=False))
    try:
        page.wait_for_selector("[data-nearby-card]", timeout=10000)
        assert page.locator("[data-readiness-row]").count() == 0
    finally:
        ctx.close()


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_nearby_set_all_undo_dismiss(browser, client, width):
    ctx, page, seed, st = open_season(browser, client, width)
    try:
        page.wait_for_selector("[data-nearby-card]", timeout=10000)
        shot(page, "races-nearby", width)
        page.click("[data-nb-set]")
        page.wait_for_selector("[data-nb-undo]", timeout=5000)
        page.click("[data-nb-undo]")
        page.wait_for_selector("[data-nb-set]", timeout=5000)
        page.click("[data-nb-dismiss]")
        page.wait_for_function("document.querySelector('[data-nearby-card]') === null")
        assert seed.calls == ["set-all", "undo", "dismiss"]
        page.reload()
        page.wait_for_selector("[data-readiness-row]", timeout=10000)
        page.wait_for_timeout(400)
        assert page.locator("[data-nearby-card]").count() == 0  # stays dismissed after a reload
    finally:
        ctx.close()


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_add_race_red_warning_with_three_choices(browser, client, width):
    ctx, page, seed, st = open_season(browser, client, width)
    try:
        page.wait_for_selector("#v3-races", timeout=10000)
        page.click("#v3-add-race") if page.locator("#v3-add-race").count() else page.evaluate("document.querySelector('[data-add-race], .v3-add-race').click()")
        page.wait_for_selector("#v3-r-date")
        page.fill("#v3-r-date", "2027-04-04")
        page.dispatch_event("#v3-r-date", "input")
        page.click('[data-pri="A"]')
        page.wait_for_selector("[data-race-warn='red']", timeout=5000)
        box = page.locator("#v3-r-warn").inner_text()
        assert "Warning" in box and "35 days" in box  # red has a word and an icon, not colour alone
        assert [b.inner_text().split("\n")[0] for b in page.locator("[data-warn-choice]").all()] == ["Make it a B race", "Keep A, with an easier goal", "Keep A as it is"]
        page.click('[data-warn-choice="easier"]')
        page.wait_for_selector("[data-warn-offer]")
        assert "2 easier weeks after Example Marathon" in page.locator(".v3-wl-offer").inner_text()
        shot(page, "add-race-red", width)
    finally:
        ctx.close()


def test_temperature_asked_once_after_a_race_and_can_be_skipped(browser, client):
    ctx, page, seed, st = open_season(browser, client, 1440)
    try:
        page.wait_for_selector("[data-readiness-row]", timeout=10000)
        page.click('.v3-rl-tabs [data-race-tab="history"]')
        page.click(".v3-hist-row [data-select-race], .v3-hist-row")
        page.wait_for_selector("[data-temp-ask]", timeout=5000)
        page.click("[data-temp-skip]")
        page.wait_for_function("document.querySelector('[data-temp-ask]') === null")
        assert ("temp", {"skip": True}) in seed.calls
        assert page.locator("[data-compare-race]").count() >= 1  # compare opens from a past race in History
    finally:
        ctx.close()


@pytest.mark.parametrize("width", [1440, 1280, 1024])
def test_season_columns_still_end_on_one_line_with_readiness_row(browser, client, width):
    ctx, page, seed, st = open_season(browser, client, width)
    try:
        page.wait_for_selector("[data-readiness-row]", timeout=10000)
        page.wait_for_selector("#v3-goal-ladder .v3-gl-body", timeout=10000)
        page.wait_for_timeout(800)
        g = page.evaluate("""() => { const b = s => document.querySelector(s).getBoundingClientRect();
          return { l: b('.v3-v4-col--l').bottom, r: b('.v3-v4-col--r').bottom }; }""")
        assert abs(g["l"] - g["r"]) <= 2, g
    finally:
        ctx.close()


class HomeSeed(hc.SeedSlow):
    def __init__(self, ready):
        super().__init__("Hold")
        self.ready = ready

    def api(self, method, path, query, body):
        if path == "/api/home/revamp" and query and "slow" in str(query):
            load = {**hc.SLOW["load"], "ready": HOME_READY if self.ready else None}
            return 200, {"lower_cards": {**hc.SLOW, "load": load}}
        return super().api(method, path, query, body)


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_home_ready_block_replaces_trend_only_in_window(browser, client, width):
    for ready in (True, False):
        ctx, st = H.make_context(browser, client, HomeSeed(ready), width=width, height=1000)
        page = ctx.new_page()
        H.watch(page, st)
        try:
            page.goto(H.ORIGIN + "/v2/home")
            page.wait_for_selector("#load .h4-bigd", timeout=10000)
            load = page.locator("#load")
            assert "0.97" in load.inner_text() and load.locator(".h4-gauge").count() == 1  # ratio and bar stay
            if ready:
                page.wait_for_selector("#load .h4-rdy")
                assert "Ready for Example Marathon?" in load.inner_text() and "last 8 weeks" not in load.inner_text()
                assert "Runs, last 14 days" not in load.inner_text() and load.locator(".h4-rdy").get_attribute("href").endswith("race=" + RID)
                OUT.mkdir(parents=True, exist_ok=True)
                page.wait_for_timeout(900)
                load.screenshot(path=str(OUT / f"home-load-ready-{width}.png"))
            else:
                assert "last 8 weeks" in load.inner_text() and load.locator(".h4-rdy").count() == 0
        finally:
            ctx.close()
