"""#2335 Playwright (in-process, no live HTTP): Draft the week menu + Guided draft, boards 22c and 22d, at 1440 and 1024 px.
Keyboard: focus stays in the dialog, Escape closes it. Every number the dialog shows is served by the preview/defaults
mock; the dialog computes none. Screenshots go to docs/revamp/qa/2026-12-23/sprint-z-2335/."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-23/sprint-z-2335"
WS = H.WS


def _d(i):
    return H.day(i)


def _sess(i, typ, name, minutes, sub=None):
    st = {"duration_minutes": minutes}
    if sub:
        st["run_subtype"] = sub
    return {"planned_date": _d(i), "session_type": typ, "name": name, "structure": st, "estimated_tss": 40}


def preview(opts):
    days = (opts or {}).get("days") or ["rest", "run", "run", "run", "rest", "run", "long"]
    sessions = []
    for i, v in enumerate(days):
        if v == "run":
            sessions.append(_sess(i, "run", "Easy 40 min", 40, "easy"))
        elif v == "long":
            sessions.append(_sess(i, "run", "Long %d min" % ((opts or {}).get("long_minutes") or 110), (opts or {}).get("long_minutes") or 110, "longrun"))
        else:
            sessions.append(_sess(i, "rest", "Rest day", 0))
    n = sum(1 for s in sessions if s["session_type"] == "run")
    return {"week_start": WS, "sessions": sessions, "kept_sessions": [{"id": "k1", "planned_date": _d(2), "session_type": "run", "name": "Easy run (kept)", "minutes": 60}],
            "totals": {"run_km": n * 6.5, "minutes": 40 * n, "duration_label": "%d h %02d" % (40 * n // 60, 40 * n % 60), "run_count": n, "strength_count": 0, "hours_cap": 8.0},
            "checks": [{"key": "hard_days", "ok": True, "text": "Hard days 48 h apart"}, {"key": "long_share", "ok": True, "text": "Long run 34% of km"}],
            "draft_notes": [], "options": opts or None}


DEFAULTS = {"week_start": WS, "phase": "build", "days": ["rest", "run", "run", "run", "rest", "run", "long"], "run_count": 5, "hours": 8.0,
            "strength_sessions": 2, "quality": ["race_pace", "threshold"], "max_quality": 2, "strides": True, "plyo": False,
            "ladders": [{"slot": "threshold", "current": "T2", "steps": [{"id": "T2", "title": "2 × 12 min", "at": "6:00–6:40/km · 267–297 W", "minutes": 51, "km": 7.3}]},
                        {"slot": "intervals", "current": "I2", "steps": [{"id": "I2", "title": "6 × 800 m", "at": "5:16–5:40/km · 315–339 W", "minutes": 50, "km": 7}]},
                        {"slot": "race_pace", "current": "R1", "steps": [{"id": "R1", "title": "2 × 15 min", "at": "6:19–6:29/km · 275–282 W", "minutes": 58, "km": 8.6}]}],
            "long": {"shorter": 90, "suggested": 110, "longest": 125, "variant": "easy"}, "stored_options": None}


class Seed(H.Seed):
    def __init__(self, ai=True):
        super().__init__()
        self.previews, self.applied, self.ai = [], [], ai

    def api(self, method, path, query, body):
        if path == "/api/week-draft/defaults":
            return 200, DEFAULTS
        if path == "/api/week-draft/preview":
            o = json.loads(body or "{}").get("options")
            self.previews.append(o)
            return 200, preview(o)
        if path == "/api/week-draft" and method == "POST":
            self.applied.append(json.loads(body or "{}"))
            return 200, dict(preview(json.loads(body or "{}").get("options")), applied=True)
        if path == "/api/week-draft/proposal":
            return 200, {"enabled": self.ai, "checked": False, "state": "none", "left": 4, "max": 4, "items": []}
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


def board(browser, client, width=1440, ai=True):
    seed = Seed(ai)
    ctx, st = H.make_context(browser, client, seed, width=width, height=1100)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector("#v3-draft-week", timeout=10000)
    return ctx, page, seed, st


@pytest.mark.parametrize("width", [1440, 1024])
def test_menu_and_three_steps_screenshots(browser, client, width):
    ctx, page, seed, st = board(browser, client, width)
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        page.click("#v3-draft-week")
        page.wait_for_selector("#gd-menu:not([hidden])")
        assert page.is_visible("#gd-quick") and page.is_visible("#gd-guided") and page.is_visible("#v3-refine-check")
        page.screenshot(path=str(OUT / ("menu-%d.png" % width)))
        page.click("#gd-guided")
        page.wait_for_selector(".gd-dlg .gd-d7")
        page.wait_for_selector(".gd-pr")
        page.screenshot(path=str(OUT / ("step1-%d.png" % width)))
        page.click("#gd-next")
        page.wait_for_selector(".gd-op")
        page.screenshot(path=str(OUT / ("step2-%d.png" % width)))
        page.click("#gd-next")
        page.wait_for_selector(".gd-day")
        page.screenshot(path=str(OUT / ("step3-%d.png" % width)))
        assert "Easy run (kept)" in page.inner_text(".gd-rev")
        page.click("#gd-create")
        page.wait_for_selector("#gd-dialog-host", state="detached")
        assert seed.applied and seed.applied[-1]["options"] is None  # all defaults: no options, same as Quick draft
        assert not H.real_errors(st), H.real_errors(st)
    finally:
        ctx.close()


def test_keyboard_focus_stays_and_escape_closes(browser, client):
    ctx, page, seed, st = board(browser, client)
    try:
        page.focus("#v3-draft-week")
        page.keyboard.press("Enter")
        page.wait_for_selector("#gd-menu:not([hidden])")
        page.keyboard.press("ArrowDown")
        assert page.evaluate("document.activeElement.id") == "gd-guided"
        page.keyboard.press("Enter")
        page.wait_for_selector(".gd-d7")
        inside = "() => !!document.activeElement.closest('.gd-dlg')"
        for _ in range(30):
            page.keyboard.press("Tab")
            assert page.evaluate(inside)
        for _ in range(30):
            page.keyboard.press("Shift+Tab")
            assert page.evaluate(inside)
        page.keyboard.press("Escape")
        page.wait_for_selector("#gd-dialog-host", state="detached")
        assert page.evaluate("document.activeElement.id") == "v3-draft-week"
        assert not seed.applied
    finally:
        ctx.close()


def test_changing_days_updates_count_and_back_keeps_answers_and_close_asks(browser, client):
    ctx, page, seed, st = board(browser, client)
    try:
        page.click("#v3-draft-week"); page.click("#gd-guided"); page.wait_for_selector(".gd-d7")
        page.click('[data-day="0"]'); page.click('[data-day="0"]')  # Mon: Rest -> Can't train -> Run
        assert page.get_attribute('[data-seg="count"][data-v="6"]', "aria-checked") == "true"
        # kept Wed: not tappable
        assert page.is_disabled('[data-day="2"]') is True
        page.click('[data-seg="count"][data-v="4"]')
        page.wait_for_timeout(500)
        assert seed.previews[-1] and seed.previews[-1]["run_count"] == 4
        page.click("#gd-next"); page.click("#gd-back")
        assert page.get_attribute('[data-seg="count"][data-v="4"]', "aria-checked") == "true"
        page.keyboard.press("Escape")
        assert page.is_visible("#gd-discard")  # a changed answer asks first
        page.click("#gd-keep")
        assert page.is_visible(".gd-d7")
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")  # Escape on the question goes back to editing
        assert page.is_visible(".gd-d7") and not page.is_visible("#gd-discard")
        page.keyboard.press("Escape"); page.click("#gd-discard")
        page.wait_for_selector("#gd-dialog-host", state="detached")
    finally:
        ctx.close()


def test_two_runs_cap_row_says_why_and_ai_off_disables_with_reason(browser, client):
    ctx, page, seed, st = board(browser, client, ai=False)
    try:
        page.click("#v3-draft-week")
        assert page.is_disabled("#v3-refine-check") and "off" in page.inner_text("#gd-refine-why").lower()
        page.click("#gd-guided"); page.wait_for_selector(".gd-d7"); page.click("#gd-next"); page.wait_for_selector(".gd-op")
        page.uncheck('[data-q="race_pace"]', force=True)
        page.check('[data-q="intervals"]', force=True)
        assert page.is_disabled('[data-q="race_pace"]')  # two ticked: the third cannot be, and the row says why
        assert "Untick one to add this" in page.inner_text(".gd-ops")
    finally:
        ctx.close()
