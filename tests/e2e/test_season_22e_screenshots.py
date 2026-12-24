"""#2336 Playwright (in-process, seeded API, no live HTTP): Performance > Season as board 22e at 1440, 1280 and
1024 px: History, Upcoming, the Add to plan popover and the added state. Asserts no clipped or overlapping text.
Screenshots land in docs/revamp/qa/2026-12-23/sprint-z-2336/. Race names and numbers are examples."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401
from test_season_quality_ladders import PANEL  # noqa: E402

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-23/sprint-z-2336"


def _past(i, name, date, km, chip, est, err, cal=True, src="stored", excluded=False):
    return {"id": f"p{i}", "name": name, "priority": "A", "date": date, "date_label": date[5:], "distance_km": km, "done": True,
            "status": "done", "chip_time_seconds": chip, "chip_time": "%d:%02d:%02d" % (chip // 3600, chip % 3600 // 60, chip % 60),
            "estimate": est, "estimate_source": src, "estimate_error_pct": err, "has_calibration": cal,
            "calibration_excluded": excluded, "calibration_used": cal and not excluded, "calibration_weight": 1.0, "tss": 200}


PAST = [_past(1, "Example Half Marathon", "2026-12-06", 21.1, 7601, "2:05:10", 1.2),
        _past(2, "Example 10K", "2026-11-08", 10, 3320, "56:02", -1.2),
        _past(3, "Trail 15K long name that must truncate cleanly", "2026-08-16", 15, 6720, "1:31:40", 22.0, src="backcast"),
        _past(4, "Example Marathon", "2026-02-15", 42.2, 17310, "4:41:15", 2.6, excluded=True),
        _past(5, "Example 5K", "2025-11-02", 5, 1500, "24:40", 1.4, cal=False),
        _past(6, "Example 10K", "2025-09-14", 10, 3400, "56:30", 0.4),
        _past(7, "Example Half", "2025-06-01", 21.1, 7900, "2:10:00", -1.0),
        _past(8, "Example Marathon", "2025-02-16", 42.2, 17500, "4:50:00", 3.0)]
UP = [{"id": f"u{i}", "name": n, "priority": p, "date": d, "date_label": d[5:], "distance_km": km, "done": False, "status": "planned",
       "goal_time": "4:30:00", "goal_sec": 16200, "estimate": "4:35:00", "estimate_sec": 16500, "planned_rpe": 7}
      for i, (n, p, d, km) in enumerate([("Example Marathon", "A", "2027-02-28", 42.2), ("Example 10K", "C", "2027-03-14", 10),
                                         ("Example Half", "B", "2027-05-02", 21.1), ("Example Marathon 2", "A", "2027-08-29", 42.2)])]
PANEL_22E = {**PANEL, "banner": None, "ladders": [
    {**PANEL["ladders"][0], "plan": {"status": "in_plan", "date": "2026-12-24", "date_label": "Thu 24", "week_start": "2026-12-21", "state": "planned"}},
    {**PANEL["ladders"][1], "plan": {"status": "none", "can_add": True, "suggested_from": None}},
    {**PANEL["ladders"][2], "plan": {"status": "none", "can_add": True, "suggested_from": "2027-01-03"}}]}
GOAL = {"bq_available": True, "goal": {"type": "marathon"}, "setup": None, "board": {
    "goal_title": "Marathon time (4:30:00)", "sub": "3 steps", "nodes": [
        {"kind": "now", "pill": "4:35", "title": "Now", "sub": "race estimate", "step": -1, "met": False, "needs_race": False},
        {"kind": "current", "pill": "sub-4:30", "title": "Sub-4:30", "sub": "Example Marathon · 28 Feb", "step": 0, "met": False, "race_id": "u0", "needs_race": False},
        {"kind": "later", "pill": "4:00:00", "title": "Sub-4", "sub": "Example Marathon 2 · 29 Aug", "step": 1, "met": False, "race_id": "u3", "needs_race": False},
        {"kind": "later", "pill": "3:45:00", "title": "3:45:00", "sub": "no date", "step": 2, "met": False, "race_id": None, "needs_race": True}],
    "current": {"title": "Sub-4:30 at Example Marathon · 28 Feb", "met": 0, "of": 2, "met_text": "0 of 2 met", "checkpoints": [
        {"key": "ctl", "label": "Fitness (CTL)", "now": "41", "need": "58", "pct": 70, "met": False, "status": {"kind": "progress", "text": "in progress"}}]}}}


class Seed(base.S):
    def __init__(self):
        super().__init__()
        self.priority = False

    def api(self, method, path, query, body):
        if path == "/api/v2/season/overview":
            _, d = super().api(method, path, query, body)
            return 200, {**d, "races": UP + PAST, "quality_ladders": PANEL_22E, "ui": {"show_c_race_targets": True}}
        if path == "/api/goal-ladder":
            return 200, GOAL
        if path == "/api/plan/session-priority/options":
            return 200, {"next_draft": {"available": True}, "this_week": {"available": True, "week_start": "2026-12-21",
                         "replaces": {"title": "Tempo", "label": "Thu 24", "date": "2026-12-24"}, "reason": None}}
        if path == "/api/plan/session-priority" and method == "POST":
            self.priority = True
            return 200, {"priority": {"slot": "intervals", "step": "I3"}, "proposed": False}
        if path == "/api/plan/session-priority" and method == "DELETE":
            self.priority = False
            return 200, {"cleared": True}
        status, data = super().api(method, path, query, body)
        return status, data


class SeedAdded(Seed):
    def api(self, method, path, query, body):
        status, data = super().api(method, path, query, body)
        if path == "/api/v2/season/overview" and self.priority:
            lad = [dict(l) for l in data["quality_ladders"]["ladders"]]
            lad[1] = {**lad[1], "plan": {"status": "priority", "step": "I3", "target_week": None, "can_add": False, "suggested_from": None}}
            data = {**data, "quality_ladders": {**data["quality_ladders"], "ladders": lad}}
        return status, data


OVERLAP = """() => {
  const bad = [];
  document.querySelectorAll('#v3-season-root *').forEach(el => {
    if (el.children.length) return;
    const t = (el.textContent || '').trim();
    if (!t) return;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') return;
    if (el.scrollWidth > el.clientWidth + 1 && cs.textOverflow !== 'ellipsis' && cs.overflow !== 'visible' && el.clientWidth > 0) bad.push(t);
  });
  const sw = document.querySelector('#v3-races .v3-tgl-labeled');
  const lab = sw && sw.querySelector('.v3-tgl-t'), knob = sw && sw.querySelector('.v3-tk');
  if (lab && knob) { const a = lab.getBoundingClientRect(), b = knob.getBoundingClientRect(); if (a.left < b.right - 1) bad.push('C-race label overlaps switch'); }
  document.querySelectorAll('#v3-races .v3-hist-row').forEach(r => {
    const cells = [...r.children].map(c => c.getBoundingClientRect());
    for (let i = 1; i < cells.length; i++) if (cells[i].left < cells[i - 1].right - 1 && cells[i].width && cells[i - 1].width) bad.push('history cells overlap: ' + r.textContent.slice(0, 30));
    if (r.scrollWidth > r.clientWidth + 1) bad.push('history row clipped: ' + r.textContent.slice(0, 30));
  });
  return bad;
}"""


def open_page(browser, client, width, seed=None):
    ctx, st = H.make_context(browser, client, seed or Seed(), width=width, height=1500)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season")
    page.evaluate("sessionStorage.clear()")
    page.reload()
    page.wait_for_selector("#v3-races", timeout=10000)
    page.add_style_tag(content="*{animation:none!important;transition:none!important}")
    return ctx, page


@pytest.mark.parametrize("width", [1440, 1280, 1024])
def test_history_upcoming_popover_added(browser, client, width):
    OUT.mkdir(parents=True, exist_ok=True)
    ctx, page = open_page(browser, client, width, SeedAdded())
    try:
        # Upcoming is the default when races are ahead
        assert page.locator('[data-race-tab="upcoming"].is-on').count() == 1
        assert "Upcoming · 4" in page.locator("#v3-races").inner_text() and "History · 8" in page.locator("#v3-races").inner_text()
        assert page.evaluate(OVERLAP) == []
        page.screenshot(path=str(OUT / f"upcoming-{width}.png"), full_page=True)
        # History: last 4, newest first, Show all 8
        page.click('[data-race-tab="history"]')
        assert page.locator("#v3-races .v3-hist-row").count() == 4
        assert page.locator("#v3-hist-all").inner_text() == "Show all 8"
        assert page.locator("#v3-races .v3-hist-row .v3-hs-date").first.inner_text() == "12-06"
        page.click("#v3-hist-all")
        assert page.locator("#v3-races .v3-hist-row").count() == 8
        assert "Earlier" not in page.locator("#v3-races").inner_text() and "(backcast)" not in page.locator("#v3-races").inner_text()
        assert page.locator("#v3-races .v3-bc").count() == 1
        assert page.locator("#v3-races .v3-use-none").count() == 1  # race without a calibration: a dash, not a switch
        assert page.locator("#v3-races button.v3-use").count() == 7
        assert page.evaluate(OVERLAP) == []
        page.screenshot(path=str(OUT / f"history-{width}.png"), full_page=True)
        # the tab stays for the session
        page.reload()
        page.wait_for_selector("#v3-races")
        assert page.locator('[data-race-tab="history"].is-on').count() == 1
        # #2358 board 24d: quality ladders sit under the races (left column), the goal ladder under race detail (right column);
        # one column under 1000 px
        q, g = page.locator("#v3-quality-ladders").bounding_box(), page.locator("#v3-goal-ladder").bounding_box()
        r = page.locator("#v3-races").bounding_box()
        assert (g["x"] > q["x"] + 100) == (width >= 1000)  # two columns: goal ladder right of the quality ladders
        assert abs(q["x"] - r["x"]) < 2 and q["y"] > r["y"] + r["height"]  # quality ladders under the races, same left edge
        # popover
        page.click('[data-lq-add="intervals"]')
        page.wait_for_selector(".v3-ql-add-pop input[value=next]:checked")
        assert "Replaces Tempo on Thu 24" in page.locator(".v3-ql-add-pop").inner_text()
        page.screenshot(path=str(OUT / f"popover-{width}.png"), full_page=True)
        page.click("[data-ap-go]")
        page.wait_for_selector("text=First in next draft")
        assert page.locator("[data-lq-undo]").count() == 1
        assert page.evaluate(OVERLAP) == []
        page.screenshot(path=str(OUT / f"added-{width}.png"), full_page=True)
        text = page.locator("#v3-season-root").inner_text()
        assert "waiting for phase" not in text and "Not in the plan this week" not in text
        assert "Pick a race" in text and "Pick a race" in page.locator("#v3-goal-ladder").inner_text()
    finally:
        ctx.close()


def test_history_opens_when_no_upcoming(browser, client):
    class NoUp(Seed):
        def api(self, method, path, query, body):
            s, d = super().api(method, path, query, body)
            if path == "/api/v2/season/overview":
                d = {**d, "races": PAST}
            return s, d

    ctx, page = open_page(browser, client, 1280, NoUp())
    try:
        assert page.locator('[data-race-tab="history"].is-on').count() == 1
    finally:
        ctx.close()
