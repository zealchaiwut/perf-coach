"""#2251 Playwright: set Recovery after this race to 1 day in the race editor, see the preview, save, then the
Week board for 21 to 27 Dec shows sessions from Tue (Mon keeps the recovery tag). In-process: TestClient serves
pages, /api/* is answered from a seeded stateful fake. No live HTTP, no UAT."""
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")

RACE_ID = "r-bangsaen21"
NEXT_WS = "2026-12-21"
DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def d21(i):
    return "2026-12-%02d" % (21 + i)


def week(ws, tss, phase):
    return {"week_start": ws, "week_end": "2026-12-27" if ws == NEXT_WS else "2026-12-20", "target_tss": tss, "phase": phase, "races": []}


class RecoverySeed(H.Seed):
    """Stateful: the saved recovery_days decides which days of 21-27 Dec are recovery."""

    def __init__(self):
        super().__init__()
        self.recovery_days = None
        self.preview_bodies, self.saves = [], []

    def effective(self):
        return 4 if self.recovery_days is None else self.recovery_days

    def race(self):
        return {"id": RACE_ID, "name": "Bangsaen21", "date": "2026-12-20", "race_date": "2026-12-20", "priority": "B", "distance_km": 21.1,
                "planned_rpe": 7, "goal_time_seconds": 6000, "done": False, "recovery_days": self.recovery_days,
                "recovery_days_default": 4, "recovery_days_effective": self.effective()}

    def overview(self):
        return {"today": "2026-12-14", "subtitle": "", "races": [self.race()], "weeks": [week("2026-12-14", 300, "build"), week(NEXT_WS, 200, "recovery")],
                "current": {"start": "2026-10-01", "end": "2027-06-01", "races": [self.race()]}, "seasons": [], "plan": {},
                "settings": {"recovery_after_a_days": 14, "recovery_after_b_days": 4}, "summary": {"starting_ctl": 40}, "ui": {}}

    def board(self):
        b = super().board()
        n = self.effective()
        days = []
        for i in range(7):
            d = d21(i)
            rec = i < n
            items = [] if (rec or i == 6) else [H.item("n%d" % i, d, "Build session %d" % i)]
            day = {"date": d, "weekday": i, "label": DOW[i], "is_preferred_rest": False, "rest_placeholder": False, "items": items}
            if rec:
                day["recovery"] = {"day": i + 1, "of": n}
            days.append(day)
        b.update(week_start=NEXT_WS, week_end=d21(6), days=days, view={"days": [{"date": d21(i), "cards": [], "ghosts": []} for i in range(7)]})
        return b

    def api(self, method, path, query, body):
        if path == "/api/v2/season/overview":
            return 200, self.overview()
        if path == "/api/load-plan/preview":
            req = json.loads(body or "{}")
            self.preview_bodies.append(req)
            rec = req.get("race_recovery_days")
            return 200, {"peak_week_tss": 300, "race_day_tsb": 8,
                         "weeks": [week("2026-12-14", 300, "build"), week(NEXT_WS, 200 if rec is None or rec >= 4 else 260, "recovery" if (rec or 0) >= 4 else "build")]}
        if path == "/api/races/" + RACE_ID and method in ("PATCH", "PUT"):
            req = json.loads(body or "{}")
            old = self.effective()
            self.saves.append(req)
            self.recovery_days = req.get("recovery_days")
            return 200, {"race": self.race(), "recovery_redraft": {"old": old, "new": self.effective(), "redrafted_days": [d21(i) for i in range(1, 6)]}}
        if path == "/api/plan/revamp-week":
            p = self.week_payload()
            p["week_start"] = NEXT_WS
            p["board"] = self.board()
            return 200, p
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


def test_race_editor_one_recovery_day_redrafts_week_board(browser, client):
    seed = RecoverySeed()
    ctx, st = H.make_context(browser, client, seed)
    try:
        page = ctx.new_page()
        H.watch(page, st)
        page.goto(H.ORIGIN + "/v2/performance?tab=season")
        page.wait_for_selector('[data-edit-race][data-select-race="%s"]' % RACE_ID, timeout=10000)
        page.locator('[data-edit-race][data-select-race="%s"]' % RACE_ID).first.click()
        page.wait_for_selector("#v3-r-rec-lab", timeout=6000)
        assert page.inner_text("#v3-r-rec-lab") == "4 days"
        assert "default B" in page.inner_text("#v3-r-rec-hint")
        assert page.locator("#v3-r-rec-reset").count() == 0

        for _ in range(3):  # 4 -> 1 day
            page.locator('[data-rec-step="-1"]').click()
        assert page.inner_text("#v3-r-rec-lab") == "1 day"
        assert page.locator("#v3-r-rec-reset").count() == 1
        # the live preview is asked about the 1-day override, without saving
        page.wait_for_function("document.querySelector('#v3-r-preview-body').innerText.includes('Week of')", timeout=6000)
        assert any(b.get("race_recovery_days") == 1 and b.get("race_id") == RACE_ID for b in seed.preview_bodies), seed.preview_bodies
        assert "200 → 260" in page.inner_text("#v3-r-preview-body")
        assert seed.saves == []

        page.locator("#v3-r-save").click()
        page.wait_for_selector(".v3-toast", timeout=6000)
        assert page.inner_text(".v3-toast") == "Recovery 4 → 1 day · Tue–Sat re-drafted"
        assert [s["recovery_days"] for s in seed.saves] == [1]

        page.goto(H.ORIGIN + "/v2/training/plan?week=" + NEXT_WS)
        page.wait_for_selector(".wk-day[data-date='%s']" % d21(0), timeout=8000)
        page.wait_for_selector(".wk-day[data-date='%s'] .sc" % d21(1), timeout=8000)
        mon = page.locator(".wk-day[data-date='%s']" % d21(0))
        assert mon.locator("[data-recovery-tag]").inner_text() == "Recovery · day 1 of 1"
        assert mon.locator(".sc").count() == 0
        for i in range(1, 6):
            col = page.locator(".wk-day[data-date='%s']" % d21(i))
            assert col.locator(".sc").count() == 1, DOW[i]
            assert col.locator("[data-recovery-tag]").count() == 0, DOW[i]
        assert page.locator("[data-recovery-tag]").count() == 1
        assert H.real_errors(st) == []
    finally:
        ctx.close()
