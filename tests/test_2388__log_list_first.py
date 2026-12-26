"""#2388 Log: List first, Month second, race names/time once. No HTTP: pure functions + static contracts."""
import pathlib
import re
import subprocess
import sys
from types import SimpleNamespace

from backend.services.revamp_home import activity_name_if_different, workout_display_name

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
HTML = (ROOT / "frontend/pages/v2-training-log.html").read_text()
CARD = (ROOT / "frontend/js/lib/session-card.js").read_text()


# AC: a race shows its name once; the activity name shows only when really different.
def test_same_name_with_year_is_hidden():
    assert activity_name_if_different("Bangsaen21 2026", "Bangsaen21") is None
    assert activity_name_if_different("Bangsaen21", "Bangsaen21 2026") is None
    assert activity_name_if_different("Bangsaen 21", "bangsaen21") is None


def test_really_different_name_is_kept():
    assert activity_name_if_different("Bangsaen21 2026", "Morning Run") == "Morning Run"
    assert activity_name_if_different("Bangsaen21", None) is None


def test_display_name_subtitle_follows_rule():
    race = SimpleNamespace(name="Bangsaen21 2026")
    assert workout_display_name(SimpleNamespace(name="Bangsaen21"), race) == {"name": "Bangsaen21 2026", "subtitle": None}
    assert workout_display_name(SimpleNamespace(name="Lunch run"), race)["subtitle"] == "Lunch run"


# AC: a race shows its time once (result label wins over minutes).
def test_race_card_time_once():
    assert "c.durationMin && !c.resultLabel" in CARD


# AC: two views, List first, remembered per user.
def test_switch_in_toolbar_list_first():
    assert 'data-view="list" aria-pressed="true"' in HTML and 'data-view="month"' in HTML
    assert HTML.index("v2-list-section") < HTML.index("v2-month-section")
    assert re.search(r'id="v2-month-section"[^>]*hidden', HTML)
    assert "state.view = 'list'" in JS


def test_view_remembered_per_user():
    assert "perf-coach:log-view:" in JS
    assert "VIEW_KEY + meId" in JS and "rememberView(state.view)" in JS


# AC: legend = session types only, same colours as chips.
def test_legend_is_the_filter_chips():
    assert "Easy / Long" not in JS and "v3-src-legend" not in JS
    for k in ("easy", "quality", "strength", "race", "missed"):
        assert f"rv-type-dot--{k}" in (ROOT / "frontend/css/revamp.css").read_text()


def test_weeks_quiet_header_not_dark():
    css = (ROOT / "frontend/css/revamp.css").read_text()
    blk = re.search(r"\.rv-training-page \.rv-log-wkbar \{([^}]*)\}", css).group(1)
    assert "background: transparent" in blk and "background: #0b1530" not in blk


def test_bundles_rebuilt():
    """Building again changes nothing, so the committed bundle is up to date."""
    bundle = ROOT / "frontend/js/log-bundle.js"
    before = bundle.read_text()
    out = subprocess.run([sys.executable, "scripts/build_page_bundles.py"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert bundle.read_text() == before
    assert "display_subtitle" in before
