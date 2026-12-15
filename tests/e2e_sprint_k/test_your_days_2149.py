"""#2149 Your days panel click-through: in-process, seeded payload, no live HTTP."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed  # noqa: E402


def item(i, name, kind, tss, rpe, sub=None, **kw):
    d = {"id": i, "workout_id": i, "date": "2026-12-10", "kind": kind, "name": name, "status": "done", "run_subtype": sub,
         "session_effort": rpe, "tss": tss, "tss_label": "%s TSS" % tss, "metrics_line": "7.2 km · 1:02:15", "counts_for": "counts for Intervals 6 × 800 m"}
    d.update(kw)
    return d


class DaysSeed(HomeSeed):
    def __init__(self):
        super().__init__()
        self.patched, self.body_patches, self.rpe = [], [], {"w-aft": 5}

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            d["your_days"] = {"groups": [
                {"kind": "last_done", "date": "2026-12-10", "label": "Thu 10 Dec",
                 "items": [item("w-run", "Afternoon Run", "run", 50, 8, "interval"),
                           item("w-aft", "Afternoon Workout", "strength", 8, self.rpe["w-aft"])]},
                {"kind": "to_review", "label": "Still to review", "items": [], "days": [
                    {"date": "2026-12-08", "label": "Tue 8 Dec", "items": [item("w-night", "Night Workout", "strength", 9, None)]}]},
                {"kind": "today", "date": "2026-12-12", "label": "Sat 12 Dec", "state": "rest", "items": [], "view": {"title": "Rest day"},
                 "freshness": "+1", "checkin_summary": {"logged": False, "weight_kg": None, "feet": None}},
                {"kind": "next_days", "empty": False, "days": [{"date": "2026-12-13", "label": "Sun 13 Dec", "items": [item("p-race", "Adda Half Marathon", "race", 121, None, race_id="r1")],
                 "race": {"panel": {"race_id": "r1", "race_name": "Adda Half Marathon"}, "priority": "C", "line": "21.1 km · goal pace 5:58 /km", "est_label": "est 2:06:00 · 121 TSS"}}]},
                {"kind": "next_week", "label": "Next week", "items": [
                    {"id": "d1", "planned_id": "d1", "date": "2026-12-14", "name": "Light strength", "tss_label": "18 TSS", "state": "draft"}]},
            ]}
            return 200, d
        if path.startswith("/api/workouts/") and method == "PATCH":
            wid = path.rsplit("/", 1)[1]
            b = json.loads(body or "{}")
            self.patched.append((wid, b))
            if "session_effort" in b:
                self.rpe[wid] = b["session_effort"]
            return 200, {"id": wid, **b}
        if path == "/api/body-log" and method == "PATCH":
            self.body_patches.append(json.loads(body or "{}"))
            return 200, {}
        if path.startswith("/api/workouts/") and path.endswith("/full"):
            return 200, {"id": path.split("/")[3], "name": "Afternoon Workout", "workout_type": "strength", "exercises_json": [], "workout_date": "2026-12-10"}
        return super().api(method, path, query, body)


@pytest.fixture
def days(browser, client):
    seed = DaysSeed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    state["dialogs"] = []
    page.on("dialog", lambda d: (state["dialogs"].append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#your-days .h4-q", timeout=8000)
    yield page, seed, state
    ctx.close()


def test_panel_order_and_labels(days):
    page, _, state = days
    heads = page.eval_on_selector_all("#your-days .h4-tlh b", "e=>e.map(x=>x.textContent)")
    assert heads == ["Thu 10 Dec", "Tue 8 Dec", "Sat 12 Dec", "Sun 13 Dec", "Next week"]
    txt = page.inner_text("#your-days")
    assert "counts for Intervals 6 × 800 m" in txt and "to review" in txt and "Race plan" in txt
    assert page.locator("#your-days .h4-beam").count() == 1
    assert page.locator("#your-days .h4-dr").count() == 1


def test_rpe_change_saves_through_log_endpoint_and_updates_in_place(days):
    page, seed, state = days
    row = page.locator("#your-days .h4-q[data-wid='w-aft']")
    row.locator("[data-tag='rpe']").click()
    page.locator(".rv-tag-menu--rpe .rv-tag-sq", has_text="6").first.click()
    page.wait_for_timeout(400)
    assert seed.patched and seed.patched[-1][0] == "w-aft" and seed.patched[-1][1].get("session_effort") == 6
    assert "6" in row.locator("[data-tag='rpe']").inner_text()
    assert state["dialogs"] == []


def test_log_sets_opens_editor(days):
    page, _, _ = days
    page.locator("#your-days [data-logsets='w-aft']").click()
    page.wait_for_selector("#v2-drawer.is-open, #v2-drawer:not([hidden])", timeout=5000)


def test_checkin_saves_to_body_log(days):
    page, seed, _ = days
    # #2198: the inline form is gone from Your days; the check-in card owns saving.
    assert page.locator("#your-days [data-feet]").count() == 0
    assert page.locator("#your-days [data-ck-log]").is_visible()
    assert page.locator("#your-days [data-ck-done]").is_hidden()
    assert seed.body_patches == []


def test_race_plan_and_draft_buttons(days):
    page, _, _ = days
    page.locator("#your-days .h4-dr").click()
    page.wait_for_selector("#v2-drawer.is-open, #v2-drawer:not([hidden])", timeout=5000)
    assert page.locator("#your-days [data-raceplan]").count() == 1
