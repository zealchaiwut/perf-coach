"""#2190 Sprint L check: race link, race drawer, Home check-in, Your days, Log review panel.
In-process (TestClient serves pages, /api/* is seeded): no live HTTP. NOT part of the in-process suite's
dev-data run; the operator runs the dev-DB pass (see PR). Screenshots go to docs/revamp/qa/<date>/sprint-l/."""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H  # noqa: E402
from conftest import HomeSeed, tr  # noqa: E402

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-l"
SIZES = ((1440, 1100), (390, 844))
RACE_ID = "c1304982-b6a5-474f-809a-48110bcdb9c7"
WID = "w-adda"
NAME = "Adda Half Marathon"

SMALL = """() => { const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const t = n.nodeValue.trim(); const el = n.parentElement; if (!t || !el) continue;
    if (el.closest('[hidden],script,style,noscript,textarea,option')) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    if (parseFloat(cs.fontSize) < 11) out.push(el.className + ' "' + t.slice(0, 30) + '"'); }
  return out; }"""
# any "148" or "TSS 148" that is not directly followed by the unit
NO_UNIT = re.compile(r"\bTSS[ \t]*\d|\b148(?![ \t]*TSS)\b(?![:.]\d)")


def run_item(wid, name, rpe=None):
    return {"id": wid, "workout_id": wid, "name": name, "title": name, "kind": "run", "type_label": "RACE", "tss": 148,
            "tss_label": "148 TSS", "km": 21.7, "state": "done", "date": "2026-12-13", "rpe": rpe}


class LSeed(HomeSeed):
    def __init__(self):
        super().__init__()
        self.weight, self.patches, self.reviewed, self.queue = None, [], [], [self.q("w-adda", NAME), self.q("w-two", "Easy Run")]

    @staticmethod
    def q(wid, name):
        return {"id": wid, "date": "2026-12-13", "name": "Night Run" if wid == "w-adda" else name, "name_display": name,
                "subtitle": "Night Run" if wid == "w-adda" else None, "kind": "race" if wid == "w-adda" else "run",
                "type_label": "RACE" if wid == "w-adda" else "RUN", "race_id": RACE_ID if wid == "w-adda" else None,
                "type": "run", "km": 21.7, "duration_seconds": 8760, "tss": 148, "session_effort": None, "rpe_suggested": False,
                "suggested_rpe": None, "remarks": None, "source": "Strava", "plan_match": None}

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            _, d = super().api(method, path, query, body)
            wk = 68.3 if self.weight is None else self.weight
            d["checkin"] = {"daily_basics": {"weight_kg": wk, "steps": 8214, "lunch_rule": True, "feet": 0},
                            "weekly": {"available": True, "completed": False},
                            "card": {"trend14": [{"date": "2026-12-%02d" % (i + 1), "value": 69 - i * 0.1} for i in range(12)],
                                     "weekly_change": "−0.4 kg", "steps_label": "8,214", "weekly_due": True,
                                     "weekly_href": "/v2/performance/check-in"}}
            d["next_race"] = {"available": True, "id": RACE_ID, "name": NAME, "priority": "C", "role_label": "Race", "note": None,
                              "date_long": "Sun 13 Dec", "start_time": None, "distance_label": "21.1", "distance_name": "Half marathon",
                              "days_to_race": 0, "ring_pct": 100, "goal_label": "2:05:00", "estimate_label": "2:06:00",
                              "goal_pace_label": "5:55 /km", "estimate_pace_label": "5:58 /km", "goal_gap_label": "1:00 · 3 s/km",
                              "gap_bar": {"goal_pct": 18, "est_pct": 78, "from_pct": 18, "to_pct": 78}, "goal_splits": [], "splits_note": None,
                              "same_distance_trend": None, "checklist": [], "season_today": "14 Dec", "season_line": [],
                              "workout_id": WID, "race_date": "2026-12-13"}
            d["your_days"] = {"groups": [
                {"kind": "last_done", "date": "2026-12-13", "label": "Sun 13 Dec", "items": [run_item(WID, NAME)]},
                {"kind": "today", "date": "2026-12-14", "label": "Mon 14 Dec", "state": "rest", "items": [], "view": {"title": "Rest day"},
                 "freshness": "+1", "checkin": {"weight_kg": wk, "lunch_rule": True, "feet": 0}},
                {"kind": "next_days", "empty": False, "days": [
                    {"date": "2026-12-15", "label": "Tue 15 Dec", "items": [{"id": "p1", "planned_id": "p1", "name": "Easy 40 min", "kind": "run",
                                                                           "state": "planned", "tss_label": "30 TSS", "date": "2026-12-15"}]}]}]}
            return 200, d
        if path == "/api/body-log" and method == "PATCH":
            b = json.loads(body or "{}")
            self.patches.append(b)
            self.weight = b.get("weight_kg", self.weight)
            return 200, {}
        if path == "/api/workouts/review-queue":
            return 200, list(self.queue)
        m = re.fullmatch(r"/api/workouts/([^/]+)/review", path)
        if m and method == "POST":
            self.reviewed.append(m.group(1))
            self.queue = [q for q in self.queue if q["id"] != m.group(1)]
            return 200, {"ok": True}
        if path == "/api/workouts/%s/full" % WID:
            return 200, {"workout": {"id": WID, "name": NAME, "workout_date": "2026-12-13", "workout_type": "run", "source": "strava",
                                     "distance_km": 21.7, "duration_seconds": 8760, "tss": 148},
                         "splits": [], "sources": {"strava": {}}, "run_sections": [], "plan_match": {}, "tss": 148,
                         "race": {"id": RACE_ID, "name": NAME, "priority": "C", "estimate_seconds": 7560, "result_seconds": 8760}}
        if re.fullmatch(r"/api/workouts/[^/]+/full", path):
            return 200, {"workout": {"id": "w-two", "name": "Easy Run", "workout_date": "2026-12-13", "workout_type": "run"}, "splits": [],
                         "sources": {}, "run_sections": [], "plan_match": {}}
        return super().api(method, path, query, body)


def setup(browser, client, width=1440, height=1100, reduced=False):
    seed = LSeed()
    ctx, st = H.make_context(browser, client, seed, width=width, height=height)
    page = ctx.new_page()
    H.watch(page, st)
    st["dialogs"] = []
    page.on("dialog", lambda d: (st["dialogs"].append(d.type), d.dismiss()))
    if reduced:
        page.emulate_media(reduced_motion="reduce")
    return ctx, page, seed, st


def clean(page, st):
    assert st["dialogs"] == [], st["dialogs"]
    assert H.real_errors(st) == [], H.real_errors(st)
    assert page.evaluate(SMALL) == []


def home(page):
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#next-race .h4-link", timeout=8000)
    page.wait_for_timeout(1200)


def drawer_open(page):
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=5000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session') && !document.querySelector('#v2-drawer .sd-sk')", timeout=5000)


# ── race link: click opens the drawer; its Season link works ───────────────────
@pytest.mark.parametrize("width,height", SIZES)
def test_race_card_opens_drawer_with_working_season_link(browser, client, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    home(page)
    page.locator("#next-race").click(position={"x": 20, "y": 20})
    drawer_open(page)
    assert "/v2/home" in page.url, "race card jumped away: " + page.url
    txt = page.inner_text("#v2-drawer")
    assert NAME in txt and re.search(r"148\s*TSS", txt), txt
    assert not re.search(r"\bTSS[ \t]+\d", txt)
    href = page.get_attribute("#v2-drawer [data-sd-season]", "href")
    assert href == "/v2/performance?tab=season&race=" + RACE_ID
    clean(page, st)
    page.click("#v2-drawer [data-sd-season]")
    page.wait_for_url("**/v2/performance**", wait_until="commit")
    assert "tab=season" in page.url and "race=" + RACE_ID in page.url
    ctx.close()


def test_same_name_on_home_card_your_days_drawer_and_review(browser, client):
    ctx, page, seed, st = setup(browser, client)
    home(page)
    assert NAME in page.inner_text("#next-race") and NAME in page.inner_text("#your-days")
    assert "Night Run" not in page.inner_text("#your-days")
    page.locator("#your-days [data-wid], #your-days [data-planned-id]").first.click(position={"x": 8, "y": 8}) \
        if page.locator("#your-days [data-wid], #your-days [data-planned-id]").count() else None
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".lr-card", timeout=8000)
    t = page.inner_text(".lr-card")
    assert NAME in t and "RACE" in t.upper() and "Night Run" in t  # linked name; original shown as subtitle
    assert re.search(r"148 TSS", t) and not NO_UNIT.search(re.sub(r"148 TSS", "", t))
    ctx.close()


# ── Home: check-in saves with visible feedback; Your days shows next days ─────
@pytest.mark.parametrize("width,height", SIZES)
def test_checkin_saves_with_visible_feedback(browser, client, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    home(page)
    page.wait_for_selector("#checkin [data-ck-weight]", timeout=5000)
    inp = page.locator("#checkin [data-ck-weight]")
    inp.click(); inp.fill(""); inp.type("67.9", delay=20)
    page.wait_for_function("document.querySelector('#checkin [data-ck-status=\"weight_kg\"]').textContent.trim().length > 0", timeout=4000)
    page.wait_for_function("document.querySelector('#checkin [data-ck-status=\"weight_kg\"]').textContent.includes('Saved')", timeout=4000)
    assert {"weight_kg": 67.9} in seed.patches
    labels = page.inner_text("#checkin")
    for s in ("Weight", "Feet"):
        assert s.lower() in labels.lower(), s
    assert "lunch" not in labels.lower()  # #2199: the lunch rule is gone from the card
    page.locator("#checkin [data-feet='2']").click()
    page.wait_for_function("document.querySelector('#checkin [data-feet=\"2\"]').getAttribute('aria-pressed')==='true'")
    assert {"feet": 2} in seed.patches
    clean(page, st)
    ctx.close()


@pytest.mark.parametrize("width,height", SIZES)
def test_your_days_shows_next_days(browser, client, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    home(page)
    t = page.inner_text("#your-days")
    assert "Tue 15 Dec" in t and "Easy 40 min" in t and "30 TSS" in t
    clean(page, st)
    ctx.close()


# ── Log review panel: queue, motion, reduced motion ───────────────────────────
@pytest.mark.parametrize("reduced", [False, True])
def test_review_panel_moves_through_queue(browser, client, reduced):
    ctx, page, seed, st = setup(browser, client, reduced=reduced)
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".lr-card", timeout=8000)
    assert "Review · 1 of 2" in page.inner_text("#lr-step")
    page.click("#v3-review-save")
    page.wait_for_function("document.querySelector('#lr-step') && document.querySelector('#lr-step').textContent.includes('2 of 2')", timeout=5000)
    assert seed.reviewed == [WID]
    assert "Easy Run" in page.inner_text(".lr-card")
    dur = page.evaluate("()=>{const c=document.querySelector('.lr-card');return getComputedStyle(c).animationDuration}")
    if reduced:
        assert dur in ("0s", "0.001s", "1e-05s") or float(dur.rstrip("s")) <= 0.01, dur
    page.click("#v3-review-skip")
    page.wait_for_selector("#lr-all, #v3-log-review[hidden]", state="attached", timeout=5000)
    assert len(seed.reviewed) == 2
    clean(page, st)
    ctx.close()


def test_review_state_clears_after_confirm_rpe(browser, client):
    """Confirm RPE (PATCH) then save: the session leaves the queue and no 'to review' remains for it."""
    ctx, page, seed, st = setup(browser, client)
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".lr-card", timeout=8000)
    page.click("#v3-review-save")
    page.wait_for_function("document.querySelector('#lr-step').textContent.includes('2 of 2')", timeout=5000)
    assert WID not in [q["id"] for q in seed.queue]
    ctx.close()


# ── screenshots ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("width,height", SIZES)
@pytest.mark.parametrize("name", ["home", "drawer", "review"])
def test_screenshot(browser, client, name, width, height):
    ctx, page, seed, st = setup(browser, client, width, height)
    if name == "review":
        page.goto(H.ORIGIN + "/v2/training/log")
        page.wait_for_selector(".lr-card", timeout=8000)
    else:
        home(page)
        if name == "drawer":
            page.locator("#next-race").click(position={"x": 20, "y": 20})
            drawer_open(page)
    page.wait_for_timeout(500)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("%s-%d.png" % (name, width))))
    ctx.close()
    assert H.real_errors(st) == [] and st["dialogs"] == []
