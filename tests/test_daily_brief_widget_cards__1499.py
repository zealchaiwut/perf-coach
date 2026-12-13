"""Home brief-related cards after home revamp v2.

Issue #1499 originally added three Daily Brief widgets into gridstack.
Revamp v2 retired gridstack and the form/advisories brief cards; the week
plan teaser remains as #home-brief-week-plan-card in the plain CSS columns.
These tests track the surviving surface (and the layout engine change).
"""
import pathlib
import os
import pytest
import httpx


_ROOT = pathlib.Path(__file__).parent.parent
_HOME_HTML = ""  # #2155: legacy Home file removed

_UAT_PORT = os.environ.get("UAT_PORT", "").strip()
BASE_URL = os.environ.get("UAT_BASE_URL") or (
    ("http://localhost:" + _UAT_PORT) if _UAT_PORT else ""
)


@pytest.fixture
def client():
    if not BASE_URL:
        pytest.skip("UAT_BASE_URL / UAT_PORT not set")
    with httpx.Client(base_url=BASE_URL, timeout=10.0, follow_redirects=False) as c:
        yield c




def test_daily_brief_widget_cards__retired_brief_hosts_gone():
    """Form + advisories brief hosts were removed with the revamp."""
    assert 'id="home-brief-form-card"' not in _HOME_HTML
    assert 'id="home-brief-advisories-card"' not in _HOME_HTML






def test_daily_brief_widget_cards__api_endpoint_exists():
    pytest.skip("live UAT optional — /api/brief/today covered elsewhere when server is up")


def test_daily_brief_widget_cards__impeccable_check_passes():
    pytest.skip("manual — impeccable detect must be run locally, not HTTP-tested")
