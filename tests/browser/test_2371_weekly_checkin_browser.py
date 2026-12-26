"""#2371 browser test (updated for #2391 steps): the page never shows the word seconds, and prompt_version is hidden at first.
Pages and scripts come from disk with a stubbed API; no live HTTP."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sync = pytest.importorskip("playwright.sync_api")

DATA = {
    "week_start": "2026-12-14", "available": True, "completed": False, "streak_days_to_a_race": 30,
    "carried_changes": [{"id": "1", "text": "x", "status": "not_yet"}],
    "self_report": {}, "current_step": 1,
    "steps": {"open": 1, "completed": False, "week_label": "Week 14 – 20 Dec · about 5 minutes",
              "summary": "287 TSS this week. Nothing needs a look.", "lines": {}, "scores": [],
              "steps": [{"n": 1, "name": "Look back", "hint": ""}, {"n": 2, "name": "Three scores", "hint": ""}, {"n": 3, "name": "Next week", "hint": ""}],
              "tiles": [{"key": "sessions", "label": "Sessions", "value": "3", "unit": "done", "sub": "1 planned", "flag": False},
                        {"key": "longest_run", "label": "Longest run", "value": "2:20:16", "unit": "", "sub": "plan 35 min", "flag": False}]}, "paste_back_href": "/coach#paste",
    "prompt_preview": "prompt_version: v9\n\nRULES: Canonical values are not recomputed.",
    "next_week": {"week_start": "2026-12-21", "week_end": "2026-12-27", "title": "This week", "blocked": [],
                  "soreness": [], "soreness_areas": ["calf"], "focus": "normal", "hours": None, "hours_default": 6},
    "snapshot": {
        "sessions_done": {"status": "ok", "value": 3, "unit": None, "display": "3 done · 1 planned"},
        "sessions_planned": {"status": "ok", "value": 1, "unit": None, "display": None},
        "longest_run_seconds": {"status": "ok", "value": 8416, "unit": "seconds", "display": "2:20:16"},
        "longest_run_target_seconds": {"status": "ok", "value": 2100, "unit": "seconds", "display": "35 min"},
        "avg_7d_kg": {"status": "ok", "value": 90.07, "unit": "kg", "display": "90.1 kg"},
    },
}
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


def _serve(route):
    url = route.request.url.replace("http://t.local", "")
    if url.startswith("/api/weekly-check-in") and "preview" not in url:
        return route.fulfill(content_type="application/json", body=json.dumps(DATA))
    if url.startswith("/api/"):
        return route.fulfill(content_type="application/json", body='{"effects":[],"signals":[]}')
    f = ROOT / "frontend/pages/v2-weekly-check-in.html" if url == "/page" else ROOT / "frontend" / url.split("?")[0].lstrip("/")
    if f.is_file():
        return route.fulfill(content_type=TYPES.get(f.suffix, "text/plain"), body=f.read_text())
    return route.fulfill(status=404, body="")


def test_no_seconds_and_prompt_hidden():
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_page()
        pg.route("**/*", lambda r: _serve(r) if r.request.url.startswith("http://t.local") else r.abort())
        pg.goto("http://t.local/page")
        pg.wait_for_selector(".wci-tile")
        text = pg.inner_text("body")
        assert "seconds" not in text.lower()
        assert "prompt_version" not in text
        assert "2:20:16" in text and "plan 35 min" in text and "3" in text
        assert "prompt_version" not in text  # the copy text is only under Discuss with AI first
        assert pg.locator(".wci-step.is-on").get_attribute("data-step") == "1"
        pg.click('[data-go="2"]')
        pg.click('[data-go="3"]')
        assert not pg.locator("#wci-preview").count()
        pg.click("#wci-discuss")
        assert not pg.locator("#wci-preview").is_visible()
        pg.click("summary")
        assert "prompt_version" in pg.inner_text("#wci-preview")
        b.close()
