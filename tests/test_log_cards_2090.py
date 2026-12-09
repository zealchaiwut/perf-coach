"""Issue #2090: Log calendar cards - explained markers, races always shown, no skipped clutter."""
from pathlib import Path

from backend.services.training_month import race_month_item

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
SVC = (ROOT / "backend/services/training_month.py").read_text()


def test_adda_half_card_shape():
    # AC: Sun 13 Dec shows Adda Half . C . 121 TSS
    it = race_month_item({"id": "race-abc", "name": "Adda Half", "priority": "C",
                          "estimated_tss": 121, "distance_km": 21.1})
    assert (it["name"], it["priority"], it["tss"], it["kind"]) == ("Adda Half", "C", 121, "race")
    assert it["race_id"] == "abc" and it["status"] == "planned"


def test_month_grid_pulls_season_races_for_every_day():
    assert "_season_race_items(session, uid, grid_start, grid_end)" in SVC
    assert "race_by_date.get(key)" in SVC


def test_no_single_letter_markers_without_tooltip():
    # AC: no bare letters; every icon carries title + aria-label, with a legend entry
    assert "['C', 'Coach plan']" not in JS and "['M', 'My plan']" not in JS
    icon = JS[JS.index("function sourceIconHtml"):JS.index("function cardTypeLabel")]
    assert "title=" in icon and "aria-label=" in icon and "SRC_SVG[ic[0]]" in icon
    for k in ("coach", "mine", "strava", "stryd"):
        assert k + ":" in JS
    assert "v3-src-legend" in JS


def test_skipped_pill_and_line_removed_from_cards():
    assert "skipLine = '';" in JS
    assert "esc(skipLabelText(item))" not in JS


def test_race_priority_badge_and_no_placeholder():
    assert "v3-prio-badge" in JS
    month = JS[JS.index("function renderMonth") if "function renderMonth" in JS else 0:JS.index("function loadMonth")]
    assert "Nothing planned" not in month and "Rest day" not in month
