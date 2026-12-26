"""Issue #2072 — Settings rebuild (static contracts, no live HTTP)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/pages/v2-settings.html").read_text()
CSS = (ROOT / "frontend/css/v2-settings.css").read_text()
INTEG = (ROOT / "frontend/js/settings-integrations.js").read_text()
SECT = (ROOT / "frontend/js/v2-settings-sections.js").read_text()
JS_FILES = [
    "settings-integrations.js", "v2-settings-sections.js", "settings-profile.js",
    "settings-thresholds.js", "settings.js",
]


def test_same_page_width_as_other_pages():
    assert "rv-settings-shell { max-width: 1120px" not in CSS
    assert "rv-shell--wide" in HTML


def test_no_us_date_formatting():
    for name in JS_FILES:
        src = (ROOT / "frontend/js" / name).read_text()
        assert not re.search(r"\.toLocale(Date|Time)?String\(", src), name


def test_sections_nav():
    nav = HTML.split('aria-label="Settings sections"')[1].split("</nav>")[0]
    # #2392: six sections; Profile and zones became Profile + Training.
    for label in ("Profile", "Training", "Connections", "Phone app", "Data", "About"):
        assert label in nav
    assert 'data-section="phone"' in nav
    assert "phone-app" in SECT  # hash alias


def test_strava_reauth_only_primary_reconnect():
    assert "function _stravaIsReauth" in INTEG
    body = INTEG.split("function renderStravaConnected")[1].split("function loadStravaDataQuality")[0]
    assert "Reconnect" in body
    assert "reauth" in body
    # Details expander holds the secondary actions
    assert "integration-details" in body


def test_stryd_password_reachable_by_hash():
    assert 'id="stryd-password"' in INTEG
    assert "stryd-password" in SECT
    assert "focus()" in SECT


def test_cp_single_named_value_with_source_and_age():
    assert "thresholds-cp-source" in HTML
    assert "Critical Power (CP):" not in HTML


def test_connection_row_last_sync_format():
    assert "_prettyClock" in INTEG and "ago" in INTEG


def test_no_text_below_11px():
    for m in re.finditer(r"font-size:\s*(\d+(?:\.\d+)?)px", CSS):
        assert float(m.group(1)) >= 11, m.group(0)
