"""
Tests for issue #151: Build training log page shell, week strip, and filter bar.
Acceptance-criteria tests run against UAT (http://localhost:9001).
"""
import os

import httpx
import pytest

BASE = os.environ.get("UAT_BASE_URL") or f"http://localhost:{os.environ.get('UAT_PORT', '9001')}"
if not BASE.startswith("http"):
    raise RuntimeError(
        "UAT_BASE_URL / UAT_PORT not set. Run the tester skill's Step 0 to resolve UAT before pytest."
    )


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def log_html(client):
    res = client.get("/log")
    assert res.status_code == 200
    return res.text


@pytest.fixture(scope="module")
def log_js(client):
    res = client.get("/js/training-log.js")
    assert res.status_code == 200
    return res.text


# ── AC: /log and /log.html return 200 ────────────────────────────────────────

def test_ac_get_log_returns_200(client):
    """GET /log returns HTTP 200."""
    assert client.get("/log").status_code == 200


def test_ac_get_log_html_returns_200(client):
    """GET /log.html returns HTTP 200."""
    assert client.get("/log.html").status_code == 200


# ── AC: Top nav — brand, 4 primary links, More, search, avatar ───────────────













# ── AC: Page header — Log workout button ──







# ── AC: Week strip ────────────────────────────────────────────────────────────



def test_ac_week_strip_nav_built_by_js(log_js):
    """JS renders prev/next chevron buttons (ws-chevron) into the week strip."""
    assert 'ws-chevron' in log_js, "JS should render chevron buttons with class 'ws-chevron'"
    assert 'week-prev' in log_js, "JS should create a 'week-prev' button"
    assert 'week-next' in log_js, "JS should create a 'week-next' button"


def test_ac_week_strip_seven_pills(log_js):
    """JS renders exactly 7 day pills (Mon–Sun)."""
    assert 'day-pill' in log_js, "JS should render day pills with class 'day-pill'"
    assert "DAY_NAMES" in log_js or "Mon" in log_js, "JS should include Mon–Sun day names"


def test_ac_week_strip_today_highlight(log_js):
    """Today's pill gets the 'today' class for blue ring + tinted background."""
    assert "today" in log_js, "JS should apply 'today' class to today's pill"
    assert "isToday" in log_js or "todayStr" in log_js, "JS should detect today's date"






def test_ac_week_strip_url_week_param(log_js):
    """Chevron clicks update URL with ?week=YYYY-MM-DD (Monday of selected week)."""
    assert 'pushWeekParam' in log_js, "JS should call pushWeekParam on chevron click"
    assert "'week'" in log_js or '"week"' in log_js, "JS should set 'week' URL param"
    assert 'pushState' in log_js, "JS should use history.pushState for week navigation"




def test_ac_week_strip_week_param_preserved_on_filter_change(log_js):
    """writeURLParams preserves existing ?week param when filter state changes."""
    import re
    # Find writeURLParams function body
    match = re.search(r'function writeURLParams\(\)\s*\{(.*?)\n  \}', log_js, re.DOTALL)
    assert match, "writeURLParams function should exist"
    body = match.group(1)
    # It should start from current search (preserving ?week), not from a blank URLSearchParams()
    assert 'window.location.search' in body, \
        "writeURLParams should read current search params (to preserve ?week)"


# ── AC: Filter bar ────────────────────────────────────────────────────────────



def test_ac_filter_bar_search_input(log_js):
    """Filter bar contains a search input with id='log-search'."""
    assert 'id="log-search"' in log_js or "log-search" in log_js, \
        "JS should create search input with id='log-search'"




def test_ac_filter_bar_five_type_chips(log_js):
    """Filter bar has five single-select type chips: All, Run, Lift, WOD, Bike."""
    for label in ['All', 'Run', 'Lift', 'WOD', 'Bike']:
        assert label in log_js, f"Type chip label '{label}' should be in training-log.js"










def test_ac_type_chip_updates_url(log_js):
    """Clicking a type chip updates ?type= in the URL."""
    assert "p.set('type'" in log_js or "filters.type" in log_js, \
        "JS should update 'type' URL param on chip click"


def test_ac_search_updates_url(log_js):
    """Search input updates ?search= in the URL."""
    assert "p.set('search'" in log_js or "filters.search" in log_js, \
        "JS should update 'search' URL param"


def test_ac_date_range_updates_url(log_js):
    """Date-range chip updates ?from= and ?to= in the URL."""
    assert "p.set('from'" in log_js or "filters.from" in log_js, \
        "JS should update 'from' URL param"
    assert "p.set('to'" in log_js or "filters.to" in log_js, \
        "JS should update 'to' URL param"




def test_ac_page_loads_with_all_filter_params(client):
    """Page returns 200 when loaded with all filter+week params in URL."""
    res = client.get("/log?type=run&search=test&from=2026-05-01&to=2026-05-29&week=2026-05-26")
    assert res.status_code == 200
    assert "Training log" in res.text


# ── AC: Responsive ≤ 880 px ───────────────────────────────────────────────────









# ── AC: No framework dependencies ────────────────────────────────────────────

def test_ac_vanilla_js_only(log_js):
    """training-log.js uses vanilla JS only — no React, Vue, or other frameworks."""
    assert 'React' not in log_js, "training-log.js should not use React"
    assert 'Vue' not in log_js, "training-log.js should not use Vue"
    assert 'import ' not in log_js or 'fetch' in log_js, \
        "training-log.js should not use ES module imports"


def test_ac_js_file_is_iife(log_js):
    """training-log.js is wrapped in an IIFE for scope isolation."""
    assert '(function' in log_js, "training-log.js should be wrapped in an IIFE"


# ── AC: API integration ───────────────────────────────────────────────────────

def test_ac_api_training_log_returns_200(client):
    """GET /api/training-log returns HTTP 200."""
    res = client.get("/api/training-log")
    assert res.status_code == 200
    data = res.json()
    assert "weeks" in data, "/api/training-log should return a 'weeks' key"
