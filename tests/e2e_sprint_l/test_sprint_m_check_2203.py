"""#2203 Sprint M check: Home on seeded dev-shaped data, in-process (TestClient serves pages, /api/* seeded; no live HTTP).
Last 8 weeks and This week are built by their owners (home_kpi_lines.trend_card / week_strip_payload), not by the test.
The jump/popover/feedback checks live in test_your_days_jump_2198.py / test_your_days_motion_2200.py (same sprint).
Screenshots go to docs/revamp/qa/<date>/sprint-m/."""
import datetime as dt
import re
from types import SimpleNamespace
import uuid

import pytest

import harness as H
from test_sprint_l_check_2190 import LSeed, SMALL, setup, home
from test_your_days_motion_2200 import DSeed
from backend.services.home_kpi_lines import trend_card, week_strip_payload
from backend.services.long_run_ladder import last_weeks_slots

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-m"
SIZES = ((1440, 1100), (390, 844))
TODAY = dt.date(2026, 12, 15)
STARTS = ["2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]
TARGET = 330
# a TSS figure that is not followed by its unit
BARE_TSS = re.compile(r"\bTSS[ \t]*\d")


def _run(d, km, secs):
    return SimpleNamespace(id=uuid.uuid4(), workout_date=d, distance_km=km, duration_seconds=secs, start_time=None, workout_type="run")


def trends():
    weeks = [{"week_start": s, "tss_total": float(v), "distance_km": 30.0, "is_current_week": s == STARTS[-1]}
             for s, v in zip(STARTS, (250, 300, 0, 310, 280, 270, 240, 0))]
    wl = {"weeks": weeks, "block_average": {"tss_total": 267, "distance_km": 30}}
    runs = [_run(dt.date(2026, 11, 3), 18, 6000), _run(dt.date(2026, 11, 29), 20, 7200), _run(dt.date(2026, 12, 8), 10, 3600)]
    return trend_card(wl, {"last8": last_weeks_slots(runs, [], TODAY)}, {"done_tss": 0, "km": 0.0})


def strip():
    days = [{"date": (dt.date(2026, 12, 14) + dt.timedelta(days=i)).isoformat(), "items": []} for i in range(7)]
    return week_strip_payload({"week_start": "2026-12-14", "days": days, "totals": {"done_tss": 0}}, TODAY, TARGET)


class MSeed(LSeed):
    def api(self, method, path, query, body):
        status, d = super().api(method, path, query, body)
        if path == "/api/home/revamp" and status == 200:
            d["lower_cards"] = {"trend": trends(), "signal": {"axes": [], "moved": []}, "load": {"scale": []},
                                "anchors": {"first": None, "others": []}, "results": {"rows": []}}
            d["week_strip"] = strip()
        return status, d


def start(browser, client, w=1440, h=1100):
    ctx, page, seed, st = setup(browser, client, w, h)
    seed.__class__ = MSeed
    home(page)
    page.wait_for_selector("#trend .h4-bars", timeout=5000)
    page.wait_for_selector("#week .h4-wk", timeout=5000)
    return ctx, page, seed, st


def clean(page, st):
    assert st["dialogs"] == [], st["dialogs"]
    assert H.real_errors(st) == [], H.real_errors(st)
    assert page.evaluate(SMALL) == []  # no text under 11 px


@pytest.mark.parametrize("width,height", SIZES)
def test_home_clean_no_lunch_rule_and_tss_units(browser, client, width, height):
    ctx, page, seed, st = start(browser, client, width, height)
    clean(page, st)
    body = page.inner_text("body")
    assert "lunch" not in body.lower()  # no lunch rule anywhere on Home
    assert not BARE_TSS.search(body), BARE_TSS.search(body).group(0)
    ctx.close()


def test_last8_slots_labels_and_average_lines(browser, client):
    ctx, page, seed, st = start(browser, client)
    t = trends()
    cols = page.locator("#trend .h4-bars")
    assert cols.count() == 2
    for i in (0, 1):
        assert cols.nth(i).locator("> div").count() == 8
    # same slot width and x in both charts, every slot
    geo = page.evaluate("""() => [...document.querySelectorAll('#trend .h4-bars')].map(b =>
      [...b.children].filter(c => c.tagName === 'DIV').map(c => { const r = c.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.width)]; }))""")
    widths = {w for row in geo for _, w in row}
    assert max(widths) - min(widths) <= 1, widths
    assert [(x - geo[0][0][0]) for x, _ in geo[0]] == [(x - geo[1][0][0]) for x, _ in geo[1]]
    # day-of-month labels and month labels from the owner payload
    xl = page.evaluate("[...document.querySelectorAll('#trend .h4-col')[0].querySelectorAll('.h4-xl')].map(r => [...r.children].map(s => s.textContent.trim().replace(/\\u00a0/g, '')))")
    assert xl[0] == [b["day"] for b in t["bars"]]
    assert xl[1] == [b["month"] or "" for b in t["bars"]] and "Oct" in xl[1] and "Nov" in xl[1] and "Dec" in xl[1]
    # average lines: the trends payload's own figures
    avgs = page.locator("#trend .h4-avg")
    assert avgs.count() == 2
    assert avgs.nth(0).inner_text().strip() == "avg 267 TSS" and t["avg_tss"] == 267
    assert avgs.nth(1).inner_text().strip() == t["avg_ladder_label"]
    # current week at 0 TSS still shows a bar
    cur = page.locator("#trend .h4-bars").first.locator("> .h4-cur")
    assert cur.count() == 1 and cur.bounding_box()["height"] > 2
    ctx.close()


def test_this_week_strip_shows_target_and_totals(browser, client):
    ctx, page, seed, st = start(browser, client)
    s = strip()
    assert s["target_tss"] == TARGET and s["done_tss"] == 0
    txt = page.inner_text("#week")
    assert "0 / %d TSS" % TARGET in re.sub(r"\s+", " ", txt), txt
    assert "– / –" not in txt and "- / -" not in txt
    assert "14 – 20 dec" in txt.lower()
    ctx.close()


def test_your_days_action_error_feedback_visible(browser, client):
    """A failed Keep shows the error state with an inline Retry (simulated 500)."""
    ctx, page, seed, st = setup(browser, client)
    seed.__class__ = type("MD", (DSeed,), {})
    home(page)
    seed.fail_next = True
    page.locator("[data-keep-draft]").click()
    page.wait_for_selector("[data-draft-row].is-error", timeout=3000)
    assert page.locator("[data-draft-row] .h4-retry").is_visible()
    assert st["dialogs"] == []
    ctx.close()


@pytest.mark.parametrize("width,height", SIZES)
def test_screenshots(browser, client, width, height):
    ctx, page, seed, st = start(browser, client, width, height)
    page.wait_for_timeout(1000)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("home-%d.png" % width)), full_page=True)
    ctx.close()
    assert H.real_errors(st) == [] and st["dialogs"] == []
