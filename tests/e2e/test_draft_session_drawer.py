"""#2214 Playwright: a draft opens in the shared session drawer from the Week board, the Home next-week strip,
Home Your days and the Log calendar. In-process (TestClient serves pages, /api/* is seeded): no live HTTP.
The seeded /api/planned-sessions answers like the real endpoint: drafts only when include_drafts=true."""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "e2e_sprint_g"))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.e2e


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOME = _load("e2e_l_conftest_2214", TESTS / "e2e_sprint_l" / "conftest.py")
DRAFT_ID = "d-draft-1"
DRAFT_DATE = "2026-12-15"
DRAFT_NAME = "Easy 40 min draft"


def draft_row():
    return {"id": DRAFT_ID, "planned_date": DRAFT_DATE, "session_type": "run", "kind": "run", "name": DRAFT_NAME, "status": "draft",
            "plan_source": "draft", "estimated_tss": 40, "duration_min": 40, "distance_km": None, "structure": {}, "run_sections": []}


def draft_item():
    return {"planned_id": DRAFT_ID, "id": DRAFT_ID, "planned_date": DRAFT_DATE, "date": DRAFT_DATE, "date_label": "Tue 15 Dec", "name": DRAFT_NAME,
            "kind": "run", "status": "draft", "state": "draft", "plan_source": "draft", "duration_min": 40, "tss": 40,
            "estimated_tss": 40, "tss_label": "40 TSS"}


class DraftSeed(HOME.HomeSeed):
    def __init__(self):
        super().__init__()
        self.requests = []

    def api(self, method, path, query, body):
        if path == "/api/planned-sessions" and method == "GET":
            self.requests.append(dict(query))
            drafts = query.get("include_drafts", [""])[0] == "true"
            d = query.get("from", [""])[0]
            rows = [draft_row()] if drafts and d == DRAFT_DATE else []
            return 200, {"from": d, "to": d, "days": [{"date": d, "planned": rows, "unplanned": []}]}
        m = re.fullmatch(r"/api/planned-sessions/%s/drawer" % DRAFT_ID, path)
        if m:
            return 200, {"planned_id": DRAFT_ID, "name": DRAFT_NAME, "planned_date": DRAFT_DATE, "state": "planned"}
        if path == "/api/plan/revamp-week":
            st, d = super().api(method, path, query, body)
            d["board"]["drafts"] = [draft_item()]
            return st, d
        if path == "/api/training/month":
            return 200, self.month()
        if path == "/api/home/revamp":
            st, d = super().api(method, path, query, body)
            d["your_days"] = {"groups": [
                {"kind": "next_days", "empty": False, "days": [{"date": DRAFT_DATE, "label": "Tue 15 Dec", "items": [draft_item()]}]},
                {"kind": "next_week", "items": [draft_item()]}]}
            d["week_strip"] = {"week_start": H.WS, "range_label": "14 to 20 Dec", "done_tss": 0, "target_tss": 300, "km": 0.0, "pct": 0, "key": [],
                               "days": [{"date": DRAFT_DATE if i == 1 else H.day(i), "dow": "D%d" % i, "day": 14 + i, "today": i == 0,
                                         "sessions": [{"id": DRAFT_ID, "label": DRAFT_NAME, "planned_id": DRAFT_ID, "date": DRAFT_DATE,
                                                       "color": "easy", "tss": 40}] if i == 1 else []} for i in range(7)]}
            return st, d
        return super().api(method, path, query, body)

    def month(self):
        days = []
        for i in range(7):
            d = H.day(i)
            days.append({"date": d, "in_month": True, "is_today": i == 0, "ghosts": [], "state": "planned",
                         "items": [draft_item() | {"planned_date": d}] if d == DRAFT_DATE else []})
        return {"month": "2026-12", "grid_start": H.day(0), "grid_end": H.day(6),
                "summary": {"tss_total": 0, "distance_km": 0, "session_count": 0, "plan_kept_label": None},
                "weeks": [{"week_start": H.WS, "days": days, "rollup": {"tss_total": 0, "distance_km": 0}, "target_meta": {}, "skipped_count": 0}]}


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


@pytest.fixture
def env(browser, client):
    seed = DraftSeed()
    ctx, st = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, st)
    yield page, seed, st
    ctx.close()


def settled(page, seed):
    page.wait_for_selector("#v2-drawer.is-open .sd", timeout=6000)
    page.wait_for_function("!document.querySelector('#v2-drawer').innerText.includes('Loading session') && !document.querySelector('#v2-drawer .sd-sk')", timeout=6000)
    txt = page.inner_text("#v2-drawer")
    assert "Could not load" not in txt, txt
    assert DRAFT_NAME in txt, txt
    assert page.locator('#v2-drawer [data-sd-variant="planned"]').count() == 1
    assert "Draft" in txt
    assert any(r.get("include_drafts") == ["true"] for r in seed.requests), seed.requests
    assert H.real_errors  # helper exists


def home(page):
    page.goto(H.ORIGIN + "/v2/home")
    page.wait_for_selector("#your-days", timeout=8000)
    page.wait_for_timeout(1200)


def test_week_board_draft_opens_in_drawer(env):
    page, seed, st = env
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector('.sc[data-sc-state="draft"]', timeout=8000)
    page.locator('.sc[data-sc-state="draft"][data-planned-id="%s"]' % DRAFT_ID).click(position={"x": 30, "y": 20})
    settled(page, seed)
    assert H.real_errors(st) == []


def test_home_next_week_strip_draft_opens_in_drawer(env):
    page, seed, st = env
    home(page)
    page.locator('#week [data-wk-session][data-pid="%s"]' % DRAFT_ID).click()
    settled(page, seed)
    assert H.real_errors(st) == []


def test_home_your_days_draft_opens_in_drawer(env):
    page, seed, st = env
    home(page)
    page.locator('#your-days [data-draft="%s"]' % DRAFT_ID).click()
    settled(page, seed)
    assert H.real_errors(st) == []


def test_home_your_days_edit_draft_opens_in_drawer(env):
    page, seed, st = env
    home(page)
    page.locator('#your-days [data-edit-draft="%s"]' % DRAFT_ID).click()
    settled(page, seed)


def test_log_calendar_draft_opens_in_drawer(env):
    page, seed, st = env
    page.goto(H.ORIGIN + "/v2/training/log?month=2026-12")
    page.wait_for_selector('.sc[data-planned-id="%s"]' % DRAFT_ID, timeout=8000)
    page.locator('.sc[data-planned-id="%s"]' % DRAFT_ID).click(position={"x": 30, "y": 20})
    settled(page, seed)


def test_failure_shows_reason_and_retry(env):
    page, seed, st = env
    real = seed.api
    seed.api = lambda m, p, q, b: (200, {"days": [{"date": DRAFT_DATE, "planned": []}]}) if p == "/api/planned-sessions" else real(m, p, q, b)
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector('.sc[data-sc-state="draft"]', timeout=8000)
    page.locator('.sc[data-sc-state="draft"]').first.click(position={"x": 30, "y": 20})
    page.wait_for_selector('#v2-drawer [data-sd-act="retry"]', timeout=6000)
    assert "Could not load session:" in page.inner_text("#v2-drawer")
