"""Playwright check for the Season load chart (board 18d) on a local UAT server.

Skips unless Playwright is installed and http://127.0.0.1:9001 is up. Signs a
session for the local user named zeal; it does not print the cookie.
"""
import os
import time
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "revamp" / "qa" / "2026-12-18" / "season-chart-d"
BASE = os.environ.get("PERF_COACH_BASE", "http://127.0.0.1:9001")


def _server_up() -> bool:
    try:
        urllib.request.urlopen(BASE + "/login", timeout=3)
        return True
    except Exception:
        return False


def _session_cookie() -> str:
    """Sign a session for the local user named zeal. Read-only lookup."""
    auth = __import__("backend.auth", fromlist=["COOKIE_NAME", "create_session_cookie"])
    db = __import__("backend.db", fromlist=["engine"])
    text = __import__("sqlalchemy", fromlist=["text"]).text
    Sess = __import__("sqlalchemy.orm", fromlist=["Session"]).Session
    with Sess(getattr(db, "engine")) as s:
        s.execute(text("SET statement_timeout = '15s'"))
        uid = s.execute(text("select id from users where name = 'zeal'")).scalar()
    if uid is None:
        pytest.skip("no local user named zeal")
    return auth.COOKIE_NAME, auth.create_session_cookie(str(uid), time.time())


def test_season_chart_three_bands(tmp_path):
    sync = pytest.importorskip("playwright.sync_api")
    if os.environ.get("PERF_COACH_E2E") != "1":
        pytest.skip("set PERF_COACH_E2E=1 to open the local UAT server")
    if not _server_up():
        pytest.skip("UAT server is not running on " + BASE)
    cookie_name, token = _session_cookie()
    errors = []
    season_failed = []
    OUT.mkdir(parents=True, exist_ok=True)
    shot = OUT / "performance-season-1440.png"
    with sync.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on(
            "response",
            lambda r: season_failed.append(r.url) if r.status >= 500 and "/api/v2/season" in r.url else None,
        )
        page.context.add_cookies([{
            "name": cookie_name,
            "value": token,
            "url": BASE,
            "httpOnly": True,
            "sameSite": "Lax",
        }])
        page.goto(BASE + "/v2/performance?tab=season", wait_until="networkidle")
        page.wait_for_selector("text=PLAN AHEAD", timeout=20000)
        svg = page.locator(".v3-plan-svg")
        assert svg.count() == 1
        text = svg.text_content() or ""
        assert "PAST" in text and "PLAN AHEAD" in text and "THIS WEEK" in text
        assert "TODAY" in text
        letters = page.locator(".v3-plan-svg text").all_text_contents()
        # Day letters sit under the opened week. Today is Friday, so F is present
        # along with the seven letters; M and the two S days are enough to see the row.
        assert letters.count("M") >= 1
        assert "TODAY" in letters
        blues = page.locator('.v3-plan-svg rect[fill="#0F4C81"]')
        assert blues.count() >= 1
        chips = [t for t in letters if t.startswith("+") or t.startswith("\u2212") or t.startswith("-")]
        assert any(t.startswith("+") for t in chips)
        assert any(t.startswith("\u2212") or t.startswith("-") for t in chips)
        card = page.locator(".v3-plan-card")
        card.screenshot(path=str(shot))
        browser.close()
    assert shot.exists() and shot.stat().st_size > 1000
    assert errors == [], errors
    assert season_failed == [], season_failed
