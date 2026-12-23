"""#2350 Playwright (in-process, no live HTTP): review card as board 23b, and the Log row below updates in place.
Test user data only; every /api call is answered by the Seed below."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_plan_settings_drawer_screenshots as base  # noqa: E402
from test_plan_settings_drawer_screenshots import browser, client  # noqa: E402,F401

H = base.H
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-24/sprint-aa-2350"
WS = "2026-12-21"


def wk(i, name):
    return {"id": "w%d" % i, "date": "2026-12-2%d" % (3 - i + 1 if i < 3 else 1), "type": "Run", "title": name, "run_subtype": None,
            "session_effort": None, "tss": 61, "row_kind": "logged", "distance_km": 8.4, "duration_seconds": 3826}


class Seed(H.Seed):
    def __init__(self, n=1):
        super().__init__()
        self.n = n
        self.fail_patch = False
        self.requests = []
        self.entries = [wk(i, "Run %d" % i) for i in range(n)]

    def queue(self):
        return [{"id": e["id"], "date": e["date"], "name": e["title"], "type": "Run", "km": 8.4, "duration_seconds": 3826, "tss": 61,
                 "source": "Stryd", "run_subtype": e["run_subtype"], "session_effort": e["session_effort"], "plan_link": {"options": []}}
                for e in self.entries]

    def api(self, method, path, query, body):
        self.requests.append((method, path))
        if path == "/api/workouts/review-queue":
            return 200, self.queue()
        if path == "/api/training-log":
            return 200, {"weeks": [{"week_start": WS, "entries": self.entries, "skipped": []}]}
        if path == "/api/weekly-rollup":
            row = {"week_start": WS, "week_end": "2026-12-27", "tss_total": sum(e["tss"] for e in self.entries)}
            return 200, row if "week_start" in query else {"weeks": [row]}
        if path == "/api/training/month":
            return 200, {"month": "2026-12", "weeks": [], "summary": {"tss_total": 61, "distance_km": 8.4, "session_count": 1}}
        m = path.startswith("/api/workouts/") and method == "PATCH"
        if m:
            if self.fail_patch:
                return 500, {"detail": "boom"}
            wid = path.rsplit("/", 1)[1]
            b = json.loads(body)
            e = next(x for x in self.entries if x["id"] == wid)
            e.update(b)
            if "session_effort" in b:
                e["tss"] = 70  # the server's number, never worked out in JS
            return 200, dict(b, id=wid, tss=e["tss"])
        if path.endswith("/review") and method == "POST":
            return 200, {"id": "x", "reviewed_at": "2026-12-24T00:00:00"}
        return super().api(method, path, query, body)


def open_log(browser, client, n=1, width=1440):
    seed = Seed(n)
    ctx, st = H.make_context(browser, client, seed, width=width, height=1000)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/training/log")
    page.wait_for_selector(".lr-card")
    return ctx, page, seed, st


def row_text(page):
    return page.inner_text('.rv-session-row[data-run-id="w0"]')


def open_row_week(page):
    page.wait_for_selector('.rv-session-row[data-run-id="w0"]', timeout=8000)


def test_sizes_match_board_23b(browser, client):
    ctx, page, seed, st = open_log(browser, client)
    try:
        page.wait_for_selector(".lr-rpe")
        g = lambda sel: page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }", sel)
        assert g("#lr-type")[1] == 36 and g("#lr-plan")[1] == 36
        assert g(".lr-rpe") == [32, 32]
        assert g(".lr-acts")[0] == 160 and g("#v3-review-save") == [160, 36]
        assert g("#v3-review-skip") == g("#lr-note") and g("#v3-review-skip")[1] == 32
        assert page.evaluate("document.querySelector('#lr-type').style && getComputedStyle(document.querySelector('#lr-type')).borderRadius") == \
            page.evaluate("getComputedStyle(document.querySelector('#lr-plan')).borderRadius")
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / "card-1440-one.png"))
    finally:
        ctx.close()


def test_enter_label_class_does_not_clash(browser, client):
    css = (H.ROOT / "frontend/css/v3-log-review.css").read_text()
    js = (H.ROOT / "frontend/js/v3-log-review.js").read_text()
    import re
    assert not re.search(r"lr-enter(?![a-z])", css + js)


def test_card_change_shows_in_row_without_month_reload(browser, client):
    ctx, page, seed, st = open_log(browser, client)
    try:
        open_row_week(page)
        before = len(seed.requests)
        page.click("#lr-type")
        page.click('[data-type="easy"]')
        page.click('.lr-rpe[data-rpe="6"]')
        page.wait_for_function("document.querySelector('.rv-session-row[data-run-id=\"w0\"] .rv-list-feel').getAttribute('data-rpe') === '6'", timeout=1000)
        txt = row_text(page)
        assert "70" in txt and "Easy" in txt and "6" in txt
        assert page.locator('.rv-session-row[data-run-id="w0"] .rv-list-feel').get_attribute("data-run-subtype") == "easy"
        new = [r for r in seed.requests[before:] if r[0] == "GET"]
        assert ("GET", "/api/training/month") not in new
    finally:
        ctx.close()


def test_row_change_shows_in_card(browser, client):
    ctx, page, seed, st = open_log(browser, client)
    try:
        open_row_week(page)
        page.click('.rv-session-row[data-run-id="w0"] [data-tag="rpe"]')
        page.locator('.rv-tag-menu--rpe .rv-tag-item', has=page.locator('.rv-tag-sq', has_text='7')).first.click()
        page.wait_for_selector('.lr-rpe.is-on[data-rpe="7"]', timeout=1000)
    finally:
        ctx.close()


def test_failed_save_rolls_back_and_offers_retry(browser, client):
    ctx, page, seed, st = open_log(browser, client)
    try:
        seed.fail_patch = True
        page.click('.lr-rpe[data-rpe="4"]')
        page.wait_for_selector("#lr-retry")
        assert page.locator(".lr-rpe.is-on").count() == 0
        assert "Could not save RPE" in page.inner_text("#v3-review-error")
        seed.fail_patch = False
        page.click("#lr-retry")
        page.wait_for_selector('.lr-rpe.is-on[data-rpe="4"]')
    finally:
        ctx.close()


@pytest.mark.parametrize("width", [1440, 1024, 390])
@pytest.mark.parametrize("n", [1, 3])
def test_screenshots(browser, client, width, n):
    ctx, page, seed, st = open_log(browser, client, n=n, width=width)
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / ("card-%d-%d.png" % (width, n))))
        if n == 3:  # entrance animation of the next card
            page.click("#v3-review-skip")
            page.wait_for_timeout(330)
            page.screenshot(path=str(OUT / ("card-%d-entering.png" % width)))
            assert page.evaluate("getComputedStyle(document.querySelector('.lr-card')).display") == "grid"
    finally:
        ctx.close()
