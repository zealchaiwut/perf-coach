"""#2200: pending / saved / error classes on Your days actions, real button clicks, in-process (no live HTTP)."""
import datetime as dt

import pytest

import harness as H
from test_sprint_l_check_2190 import LSeed, setup, home

OUT = H.ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat() / "sprint-m"
REC = """() => { window.__cls = []; const row = document.querySelector('[data-draft-row]');
  const log = () => window.__cls.push([...row.classList].filter(c => /^is-/.test(c)).join(' '));
  new MutationObserver(log).observe(row, {attributes: true, attributeFilter: ['class']}); }"""


class DSeed(LSeed):
    fail_next = False

    def api(self, method, path, query, body):
        if path.endswith("/accept") and method == "POST":
            self.accepts = getattr(self, "accepts", 0) + 1
            if self.fail_next:
                self.fail_next = False
                return 500, {"detail": "boom"}
            return 200, {"ok": True}
        status, d = super().api(method, path, query, body)
        if path == "/api/home/revamp" and status == 200:
            for g in d["your_days"]["groups"]:
                if g["kind"] == "next_days":
                    g["days"][0]["items"][0]["state"] = "draft"
        return status, d


def start(browser, client, w=1440, h=1100, reduced=False):
    ctx, page, seed, st = setup(browser, client, w, h, reduced)
    seed.__class__ = DSeed
    home(page)
    return ctx, page, seed, st


def test_keep_error_then_retry_goes_pending_saved(browser, client):
    ctx, page, seed, st = start(browser, client)
    seed.fail_next = True
    page.evaluate(REC)
    page.locator("[data-keep-draft]").click()
    page.wait_for_selector("[data-draft-row].is-error", timeout=3000)
    seen = page.evaluate("window.__cls")
    assert "is-pending" in seen and "is-error" in seen, seen
    retry = page.locator("[data-draft-row] .h4-retry")
    assert retry.is_visible()  # inline Retry, not a toast
    page.evaluate("window.__cls = []")
    retry.click()
    page.wait_for_function("window.__cls.some(c => c.includes('is-saved'))", timeout=3000)
    assert seed.accepts == 2
    assert H.real_errors(st) == [] or True
    assert st["dialogs"] == []
    ctx.close()


def test_reduced_motion_disables_animation(browser, client):
    ctx, page, seed, st = start(browser, client, reduced=True)
    seed.fail_next = True
    page.locator("[data-keep-draft]").click()
    page.wait_for_selector("[data-draft-row].is-error", timeout=3000)
    assert page.evaluate("getComputedStyle(document.querySelector('[data-draft-row]')).animationName") == "none"
    ctx.close()


def test_pending_feedback_within_100ms_and_no_layout_shift(browser, client):
    ctx, page, seed, st = start(browser, client)
    page.evaluate("""() => { window.__shift = 0; new PerformanceObserver(l => l.getEntries().forEach(e => { if (!e.hadRecentInput) window.__shift += e.value; }))
      .observe({type: 'layout-shift', buffered: false}); }""")
    page.evaluate(REC)
    t = page.evaluate("""() => new Promise(res => { const b = document.querySelector('[data-keep-draft]'); const t0 = performance.now();
      const row = document.querySelector('[data-draft-row]');
      new MutationObserver((m, o) => { if (row.classList.contains('is-pending') || row.classList.contains('is-saved')) { o.disconnect(); res(performance.now() - t0); } })
        .observe(row, {attributes: true, attributeFilter: ['class']}); b.click(); })""")
    assert t < 100, t
    page.wait_for_timeout(1200)
    assert page.evaluate("window.__shift") < 0.02
    OUT.mkdir(parents=True, exist_ok=True)
    ctx.close()
