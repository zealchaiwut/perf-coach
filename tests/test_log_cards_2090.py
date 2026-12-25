"""Issue #2090: Log calendar cards - explained markers, races always shown, no skipped clutter."""
from pathlib import Path

from backend.services.training_month import race_month_item

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-training-log.js").read_text()
SC = (ROOT / "frontend/js/lib/session-card.js").read_text()
SVC = (ROOT / "backend/services/training_month.py").read_text()


def test_adda_half_card_shape():
    # AC: Sun 13 Dec shows Adda Half . C . 121 TSS
    it = race_month_item({"id": "race-abc", "name": "Adda Half", "priority": "C",
                          "estimated_tss": 121, "distance_km": 21.1})
    assert (it["name"], it["priority"], it["tss"], it["kind"]) == ("Adda Half", "C", 121, "race")
    assert it["race_id"] == "abc" and it["status"] == "planned"


def test_month_grid_pulls_season_races_for_every_day():
    # #2112: the month grid reads every week (races included) from week_view.
    assert "week_view(session, uid, week_start, today=today)" in SVC
    assert "vd.get(\"items\")" in SVC


def test_no_single_letter_markers_without_tooltip():
    # AC: no bare letters; every source label carries title + aria-label (now in the shared session card, #2099)
    assert "['C', 'Coach plan']" not in SC and "['M', 'My plan']" not in SC
    src = SC[SC.index("function sourceHtml"):SC.index("function noteHtml")]
    assert "title=" in src and "aria-label=" in src
    for k in ("coach", "mine", "strava", "stryd"):
        assert k + ":" in SC
    assert "v3-src-legend" not in JS  # #2388: the legend is session types only; source icons keep their tooltips


def test_skipped_pill_and_line_removed_from_cards():
    # Skipped is its own card state (shown only with Show skipped), not a pill/line on other cards.
    assert "esc(skipLabelText(item))" not in JS and "skipLabelText" not in SC
    assert "sc-chip--skipped" in SC


def test_race_priority_badge_and_no_placeholder():
    # Race priority lives in the type chip: "Race · C"
    assert "st === 'race' && c.priority" in SC
    month = JS[JS.index("function renderMonth") if "function renderMonth" in JS else 0:JS.index("function loadMonth")]
    assert "Nothing planned" not in month and "Rest day" not in month
