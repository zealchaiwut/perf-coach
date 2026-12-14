"""#2166 /v2/season is gone; old links redirect to the season tab, keeping the query string."""
import pathlib
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.main import app

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _client():
    import time, uuid
    from backend.auth import COOKIE_NAME, create_session_cookie

    c = TestClient(app)
    c.cookies.set(COOKIE_NAME, create_session_cookie(str(uuid.uuid4()), time.time()))
    return c


def test_v2_season_redirects_with_query():
    r = _client().get("/v2/season?race=x", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/v2/performance?tab=season&race=x"


def test_v2_season_redirects_without_query():
    r = _client().get("/v2/season", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/v2/performance?tab=season"


def test_no_frontend_file_links_to_v2_season_page():
    for p in (ROOT / "frontend").rglob("*"):
        if p.suffix in (".js", ".html") and p.is_file():
            assert "/v2/season\"" not in p.read_text() and "/v2/season'" not in p.read_text(), p


@pytest.mark.skipif(not shutil.which("node"), reason="node missing")
def test_home_race_card_dom():
    r = subprocess.run(["node", str(ROOT / "tests/frontend/home-race-card-2166.test.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
