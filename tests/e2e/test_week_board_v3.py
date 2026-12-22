"""#2279 Week board v3 at 1440 and 390 px (board 20b): season load strip, session cards with step / pace / power /
RPE / why, and the check line. In-process: TestClient serves the pages, /api/* is seeded (no live HTTP)."""
import importlib.util
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOME = _load("e2e_l_conftest_2279", TESTS / "e2e_sprint_l" / "conftest.py")
DATE = "2026-12-15"


def _weeks():
    import datetime as dt
    first = dt.date(2026, 11, 30)
    out = []
    for i in range(10):
        ws = first + dt.timedelta(weeks=i)
        out.append({"week_start": ws.isoformat(), "week_end": (ws + dt.timedelta(days=6)).isoformat(), "training_tss": 250 + i * 5,
                    "race_tss": 0, "done_tss": 240 if ws < dt.date(2026, 12, 14) else None, "done_race_tss": 0, "phase": "Build"})
    return out


def _cw():
    days = []
    for i, st in enumerate(["done", "done", "planned", "draft", "missed", "race", "empty"]):
        days.append({"date": "2026-12-%02d" % (14 + i), "letter": "MTWTFSS"[i], "state": st, "done_tss": 60 if st == "done" else 0,
                     "planned_tss": 50 if st == "planned" else 0, "race_tss": 80 if st == "race" else 0, "draft_tss": 45 if st == "draft" else 0})
    return {"week_start": "2026-12-14", "week_end": "2026-12-20", "phase": "Build", "span": "14 – 20 DEC", "target_tss": 300, "done_tss": 120,
            "planned_remaining_tss": 50, "missed_tss": 0, "race_tss": 80, "pace": "on pace", "pace_pct": 40, "today_index": 0, "days": days,
            "draft_tss": 45}


def run_item(i, **kw):
    base = {"id": "p%d" % i, "planned_id": "p%d" % i, "planned_date": DATE, "date": DATE, "kind": "run", "status": "planned",
            "state": "planned", "plan_source": "mine", "source": "mine", "sources": [], "duration_min": 55, "distance_km": 9.2,
            "tss": 62, "estimated_tss": 62, "name": "5 × 6 min threshold", "slot": "threshold", "ladder_step": "T3",
            "kind_label": "Run", "detail_label": "Threshold T3",  # #2314: pills come from the payload
            "pace_line": "Pace 6:40–6:00/km", "power_line": "Power 267–297 W", "rpe_line": "RPE 7",
            "structure_line": "warm-up 15 min · jog 2 min between · cool-down 10 min", "why": "T3 sized to this week's quality budget",
            "strength_rows": []}
    base.update(kw)
    return base


class Seed(HOME.HomeSeed):
    def api(self, method, path, query, body):
        if path == "/api/v2/season/strip":
            return 200, {"today": "2026-12-14", "weeks": _weeks()[:7], "current_week": _cw(), "viewed_week": "2026-12-14",
                         "season_url": "/v2/performance?tab=season"}
        if path == "/api/plan/revamp-week":
            st, d = super().api(method, path, query, body)
            strength = run_item(2, kind="strength", name="Strength A · lower", slot="strength", ladder_step=None, pace_line=None,
                                kind_label="Strength", detail_label="Lower (A)",
                                power_line=None, rpe_line="RPE 8", structure_line=None,
                                strength_rows=[{"name": "Back squat", "text": "3 × 5 @ RPE 8", "last": "last 80 kg × 5"}])
            d["board"]["days"][1]["items"] = [run_item(1), strength]
            d["board"]["checks"] = [
                {"key": "hard_days", "ok": True, "text": "Hard days 48 h apart"},
                {"key": "long_run_share", "ok": True, "text": "Long run share 28% (max 30%)"},
                {"key": "strength", "ok": False, "text": "1 of 2 strength"},
                {"key": "intensity", "ok": True, "text": "Intensity z1 80 / z2 15 / z3 5 vs 80 / 15 / 5"},
                {"key": "hours", "ok": True, "text": "6.5 of 8 h planned"}]
            return st, d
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


@pytest.mark.parametrize("width", [1440, 390])
def test_strip_cards_and_check_line_match_board_20b(browser, client, width):
    ctx, _ = H.make_context(browser, client, Seed(), width=width, height=1100)
    page = ctx.new_page()
    try:
        page.goto(H.ORIGIN + "/v2/training/plan")
        page.wait_for_selector("#v3-week-strip svg.v3-plan-svg", timeout=8000)
        strip = page.locator("#v3-week-strip")
        assert strip.locator("[data-this-week]").count() == 1                       # coral this-week panel
        assert "TODAY" in strip.inner_text() and "on pace" in strip.inner_text()
        assert strip.locator("[data-day-state='draft']").count() == 1               # draft = dashed coral day bar
        assert strip.locator("[data-day-state='draft']").get_attribute("stroke-dasharray")
        assert strip.locator("#v3-strip-open-season").get_attribute("href") == "/v2/performance?tab=season"
        card = page.locator('.sc[data-planned-id="p1"]')
        card.wait_for(timeout=8000)
        txt = card.inner_text()
        for want in ("threshold", "T3", "5 × 6 min threshold", "Pace 6:40–6:00/km", "Power 267–297 W", "RPE 7", "warm-up 15 min", "55 min"):
            assert want.lower() in txt.lower(), want
        assert txt.lower().index("pace") < txt.lower().index("power")                # pace line, then power line
        assert page.locator(".sc-why").first.inner_text().startswith("T3")
        assert "3 × 5 @ RPE 8" in page.locator('.sc[data-planned-id="p2"]').inner_text()
        assert page.locator(".sc-ex-last").count() == 1
        checks = page.locator(".wk-rule[data-check]")
        assert checks.count() == 5
        assert "Intensity" in page.locator('[data-check="intensity"]').inner_text()
        assert "h planned" in page.locator('[data-check="hours"]').inner_text()
    finally:
        ctx.close()


def test_clicking_a_strip_week_opens_it(browser, client):
    ctx, _ = H.make_context(browser, client, Seed(), width=1440, height=1100)
    page = ctx.new_page()
    try:
        page.goto(H.ORIGIN + "/v2/training/plan")
        page.wait_for_selector("#v3-week-strip svg.v3-plan-svg", timeout=8000)
        asked = []
        page.on("request", lambda r: asked.append(r.url) if "/api/plan/revamp-week" in r.url else None)
        page.locator('#v3-week-strip g[data-week="2026-12-21"]').click(force=True)
        page.wait_for_function("true")
        for _ in range(50):
            if any("2026-12-21" in u for u in asked):
                break
            page.wait_for_timeout(100)
        assert any("2026-12-21" in u for u in asked), asked  # the seed is fixed; the request proves the week opened
    finally:
        ctx.close()
