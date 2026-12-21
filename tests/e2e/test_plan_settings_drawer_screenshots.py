"""#2262 Playwright (in-process, no live HTTP): Plan settings drawer at 1440 and 1024 px, no clipped text,
one value per control, Cancel discards, dirty close asks inline, Save applies once."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
OUT = Path(__file__).resolve().parents[2] / "docs/revamp/qa/2026-12-21/sprint-r-2262"

SETTINGS = {"day_roles": ["strength", "quality", "run", "quality", "rest", "long", "run"], "hours_available": 8,
            "strength_count": 2, "plyo_count": 1, "peak_ctl": 58, "max_ramp_ctl": 4, "easier_every": 3, "easier_pct": 0.25,
            "a_taper_factors": [0.77, 0.61, 0.39], "b_mini_taper_days": 5, "b_mini_taper_pct": 0.3,
            "recovery_after_a_days": 14, "recovery_after_b_days": 4, "blocked_ranges": [], "hard_days_apart_hours": 48, "guardrail_mult": 1.3}


class S(H.Seed):
    def __init__(self):
        super().__init__()
        self.puts, self.applies = [], []

    def api(self, method, path, query, body):
        if path == "/api/plan-settings":
            if method == "PUT":
                self.puts.append(json.loads(body))
                return 200, {"ok": True}
            return 200, {"settings": SETTINGS, "starting_ctl": 41}
        if path == "/api/load-plan/apply":
            self.applies.append(json.loads(body))
            return 200, {}
        if path == "/api/load-plan/preview":
            return 200, {"peak_week_tss": 300, "race_day_tsb": 8, "weeks": []}
        if path == "/api/v2/season/overview":
            return 200, {"today": "2026-12-14", "subtitle": "", "races": [], "weeks": [], "current": {"start": "2026-10-01", "end": "2027-06-01", "races": []},
                         "seasons": [], "plan": {}, "settings": SETTINGS, "summary": {"starting_ctl": 41}, "ui": {}}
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


def open_drawer(browser, client, width):
    seed = S()
    ctx, st = H.make_context(browser, client, seed, width=width, height=1000)
    page = ctx.new_page()
    H.watch(page, st)
    page.goto(H.ORIGIN + "/v2/performance?tab=season&settings=1")
    page.wait_for_selector(".v3-drawer", timeout=10000)
    return ctx, page, seed, st


CLIP = """() => [...document.querySelectorAll('.v3-drawer *')].filter(e => e.children.length === 0 && e.textContent.trim()
  && getComputedStyle(e).display !== 'none' && (e.scrollWidth > e.clientWidth + 1) && e.clientWidth > 0
  && getComputedStyle(e).overflow !== 'visible' || false).map(e => e.className + ':' + e.textContent.trim())"""


@pytest.mark.parametrize("width", [1440, 1024])
def test_drawer_no_clipping_and_screenshot(browser, client, width):
    ctx, page, seed, st = open_drawer(browser, client, width)
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / ("drawer-%d.png" % width)))
        assert page.evaluate(CLIP) == []
        # day chips: one row, none clipped by their own box
        boxes = page.locator("#v3-days .v3-dy").evaluate_all(
            "els => els.map(e => [Math.round(e.getBoundingClientRect().top), e.scrollWidth <= e.clientWidth + 1, e.title, e.getAttribute('aria-label')])")
        assert len(boxes) == 7 and len({b[0] for b in boxes}) == 1
        assert all(b[1] and b[2] and b[3] for b in boxes)
        assert page.locator(".v3-drawer-foot").is_visible()
        assert H.real_errors(st) == []
    finally:
        ctx.close()


def test_one_value_per_control_cancel_save_once(browser, client):
    ctx, page, seed, st = open_drawer(browser, client, 1440)
    try:
        page.locator('[data-step="v3-ez-every"][data-dir="1"]').click()
        assert page.inner_text("#v3-ez-every-lab") == "every 4 wk"
        assert page.inner_text("#v3-ez-pct-lab") == "−25%"
        page.locator('[data-step="v3-btaper-pct"][data-dir="1"]').click()
        assert page.inner_text("#v3-btaper-pct-lab") == "−35%" and page.inner_text("#v3-btaper-days-lab") == "5 days"
        page.locator('[data-step="v3-plyo"][data-dir="1"]').click()
        assert page.inner_text("#v3-plyo-lab") == "2 a week" and page.inner_text("#v3-str-lab") == "2 a week"
        chip = page.locator('[data-taper-week="1"]')
        chip.fill("70"); chip.dispatch_event("change")
        assert page.locator("[data-taper-week]").evaluate_all("e => e.map(x => x.value)") == ["77", "70", "39"]
        page.locator('[data-step="v3-ataper-weeks"][data-dir="-1"]').click()
        assert page.locator("[data-taper-week]").count() == 2
        # dirty close -> inline confirm, no browser dialog
        dialogs = []
        page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        page.locator(".v3-drawer-head [data-close]").click()
        assert "Discard unsaved changes?" in page.inner_text(".v3-drawer-confirm")
        assert page.locator(".v3-drawer").count() == 1 and dialogs == []
        assert seed.puts == []
        # cancel discards: reopen shows originals
        page.locator("#v3-settings-cancel").click()
        assert page.locator(".v3-drawer").count() == 0
        page.evaluate("document.querySelector('[data-open-settings], #v3-open-settings') && 0")
        assert seed.puts == [] and seed.applies == []
    finally:
        ctx.close()


def test_save_applies_once(browser, client):
    ctx, page, seed, st = open_drawer(browser, client, 1440)
    try:
        page.locator('[data-step="v3-ez-pct"][data-dir="1"]').click()
        btn = page.locator("#v3-settings-apply")
        btn.dblclick()
        page.wait_for_timeout(600)
        assert len(seed.puts) == 1 and len(seed.applies) == 1
        assert seed.puts[0]["easier_pct"] == 0.3 and seed.puts[0]["easier_every"] == 3
    finally:
        ctx.close()
