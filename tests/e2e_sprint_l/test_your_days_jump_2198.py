"""#2198: Your days today row, check-in jump, shared ? popover, content-height panel. In-process (no live HTTP).
Screenshots go to docs/revamp/qa/<date>/sprint-m/."""
import datetime as dt
import json

import pytest

import harness as H
from test_sprint_l_check_2190 import LSeed, setup, home

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-m"
SIZES = ((1440, 1100), (390, 844))


class MSeed(LSeed):
    """Tue 15 Dec rest day, nothing logged yet."""

    def api(self, method, path, query, body):
        if path == "/api/body-log" and method == "PATCH":
            b = json.loads(body or "{}")
            self.patches.append(b)
            self.weight = b.get("weight_kg", self.weight)
            return 200, {}
        status, d = super().api(method, path, query, body)
        if path == "/api/home/revamp" and status == 200:
            d["checkin"]["daily_basics"] = {"weight_kg": self.weight, "steps": None, "lunch_rule": None, "feet": None}
            for g in d["your_days"]["groups"]:
                if g["kind"] == "today":
                    g["date"], g["label"] = "2026-12-15", "Tue 15 Dec"
                    g.pop("checkin", None)
                    g["checkin_summary"] = {"logged": self.weight is not None, "weight_kg": self.weight, "feet": None}
        return status, d


def start(browser, client, w=1440, h=1100, reduced=False):
    ctx, page, seed, st = setup(browser, client, w, h, reduced)
    seed.__class__ = MSeed
    seed.weight = None
    home(page)
    return ctx, page, seed, st


def test_today_row_has_no_inline_form_and_jump_works(browser, client):
    ctx, page, seed, st = start(browser, client)
    row = page.locator("#your-days")
    assert "Rest day" in row.inner_text()
    assert row.locator("input").count() == 0
    btn = row.locator("[data-ck-log]")
    assert btn.is_visible()
    btn.click()
    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-ck-weight')", timeout=4000)
    page.wait_for_timeout(700)
    top = page.evaluate("document.getElementById('checkin').getBoundingClientRect().top")
    assert 0 <= top < 700, top  # card is in view after the jump
    page.fill("#checkin [data-ck-weight]", "89.5")
    page.wait_for_function("document.querySelector('#your-days [data-ck-done]') && !document.querySelector('#your-days [data-ck-done]').hidden", timeout=5000)
    assert "Check-in done" in row.inner_text() and "89.5 kg" in row.inner_text()
    assert {"weight_kg": 89.5} in seed.patches
    ctx.close()


def test_reduced_motion_jump_instant_no_pulse(browser, client):
    ctx, page, seed, st = start(browser, client, reduced=True)
    page.locator("#your-days [data-ck-log]").click()
    page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-ck-weight')", timeout=2000)
    assert page.evaluate("document.querySelectorAll('#checkin.h4-pulse, #checkin [class*=pulse]').length") == 0
    ctx.close()


def test_help_popover_does_not_shift_layout(browser, client):
    ctx, page, seed, st = start(browser, client)
    # the seed carries no field help text, so mount real ? triggers in both panels
    page.evaluate("""() => { ['#your-days .h4-qt', '#checkin'].forEach(sel => { const h = document.querySelector(sel);
      h.insertAdjacentHTML('beforeend', '<button type="button" class="h4-help" data-h4-tip="Help text for this field" aria-label="Help">?</button>'); }); }""")
    m = "[document.getElementById('checkin').getBoundingClientRect().height, document.getElementById('your-days').getBoundingClientRect().height]"
    for sel in ("#your-days .h4-help", "#checkin .h4-help"):
        before = page.evaluate(m)
        page.locator(sel).click()
        page.wait_for_selector("#h4-pop", timeout=2000)
        assert page.evaluate(m) == before
        assert page.evaluate("getComputedStyle(document.getElementById('h4-pop')).position") in ("absolute", "fixed")
        page.keyboard.press("Escape")
        page.wait_for_function("!document.getElementById('h4-pop') || document.getElementById('h4-pop').hidden || !document.getElementById('h4-pop').isConnected", timeout=2000)
    ctx.close()


def test_your_days_is_content_height_at_1440(browser, client):
    ctx, page, seed, st = start(browser, client)
    gap = page.evaluate("""() => { const p = document.getElementById('your-days'); const r = p.getBoundingClientRect();
      let bottom = 0; p.querySelectorAll('*').forEach(e => { const b = e.getBoundingClientRect(); if (b.height && b.bottom > bottom) bottom = b.bottom; });
      return r.bottom - bottom; }""")
    assert gap < 60, gap
    ctx.close()


@pytest.mark.parametrize("width,height", SIZES)
def test_screenshots(browser, client, width, height):
    ctx, page, seed, st = start(browser, client, width, height)
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / ("your-days-%d.png" % width)))
    page.locator("#your-days [data-ck-log]").click()
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / ("your-days-jump-%d.png" % width)))
    ctx.close()
    assert H.real_errors(st) == [] and st["dialogs"] == []
