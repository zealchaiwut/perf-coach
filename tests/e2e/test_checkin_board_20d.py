"""#2281 board 20d: the weekly check-in page with the Next week block and the What this changes panel.
In-process: TestClient serves the page, /api/* is seeded (no live HTTP)."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
SHOTS = Path(__file__).parent / "screenshots"


def _payload(nw=None):
    base = {"week_start": "2026-12-21", "week_end": "2026-12-27", "blocked": [], "hours": None, "hours_default": 8,
            "soreness": [], "soreness_areas": ["calf", "achilles", "shin", "knee", "hip", "back"], "focus": "normal", "drafted": False}
    base.update(nw or {})
    return {"week_start": "2026-12-14", "available": True, "completed": False, "id": "c1", "streak_days_to_a_race": 70,
            "snapshot": {}, "carried_changes": [], "self_report": {"feet": 1, "bed_bucket": "3-4", "motivation": "ok", "note": None},
            "next_week": base, "prompt_preview": "prompt_version: x"}


class Seed(H.Seed):
    def __init__(self):
        super().__init__()
        self.nw, self.previews, self.patches = {}, [], []

    def api(self, method, path, query, body):
        if path == "/api/weekly-check-in" and method == "GET":
            return 200, _payload(self.nw)
        if path == "/api/weekly-check-in" and method == "PATCH":
            b = json.loads(body)
            self.patches.append(b)
            if "soreness" in b:
                self.nw["soreness"] = b["soreness"]
            return 200, {**_payload(self.nw), "drafted": {"drafted": True}} if b.get("complete") else _payload(self.nw)
        if path == "/api/weekly-check-in/preview":
            b = json.loads(body)
            self.previews.append(b)
            hours = b.get("next_hours") or 8
            effects = [{"key": "hours", "icon": "h", "title": "Hours %g h" % hours, "detail": "from the draft"}]
            for s in b.get("soreness") or []:
                effects.append({"key": "soreness", "icon": "!", "title": s["area"].capitalize() + " · " + s["severity"],
                                "detail": "rules: notice only (real would remove plyo)"})
            return 200, {"effects": effects, "signals": [{"key": "threshold", "label": "Threshold T2", "detail": "step up to T3"}],
                         "two_in_a_row": []}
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


def test_checkin_next_week_block_matches_board_20d(browser):
    seed = Seed()
    ctx, _ = H.make_context(browser, H.authed_client(), seed, width=1440, height=1400)
    page = ctx.new_page()
    try:
        page.goto(H.ORIGIN + "/v2/performance/check-in")
        page.wait_for_selector("#wci-next", timeout=8000)
        nxt = page.locator("#wci-next")
        txt = nxt.inner_text()
        for want in ("Days I can't train", "Hours available", "From Plan settings: 8 h", "Soreness", "Focus",
                     "Normal", "Easier week", "Push a bit", "Complete and draft"):
            assert want in txt, want
        assert nxt.locator("[data-nw-day]").count() == 7
        assert [b.inner_text().split(" ·")[0] for b in nxt.locator("[data-nw-sore]").all()] == \
            ["Calf", "Achilles", "Shin", "Knee", "Hip", "Back", "None"]
        # tap calf once = light, the panel (from the API) shows the effect and the signals
        nxt.locator('[data-nw-sore="calf"]').click()
        page.wait_for_selector('[data-effect="soreness"]', timeout=8000)
        assert "Calf · light" in page.locator("#wci-effects").inner_text()
        assert "signals from this week" in page.locator("#wci-effects").inner_text().lower()
        assert seed.previews[-1]["soreness"] == [{"area": "calf", "severity": "light"}]
        page.locator('#wci-next [data-nw-hours="-0.5"]').click()
        page.locator('#wci-next [data-nw-hours="-0.5"]').click()
        page.wait_for_function("document.querySelector('#wci-hours').textContent.trim() === '7 h'")
        page.wait_for_function("document.querySelector('[data-effect=hours]').innerText.includes('Hours 7 h')")
        SHOTS.mkdir(exist_ok=True)
        page.screenshot(path=str(SHOTS / "checkin_20d.png"), full_page=True)
        page.locator("#wci-complete").click()
        page.wait_for_selector("#wci-next", timeout=8000)
        done = [p for p in seed.patches if p.get("complete")][-1]
        assert done["next_hours"] == 7.0 and done["soreness"] == [{"area": "calf", "severity": "light"}]
    finally:
        ctx.close()
