"""#2150 K-3: Next goal race card. Pure helpers + static contracts, in-process only."""
import re
from pathlib import Path

from backend.services import revamp_home as rh

JS = Path("frontend/js/home-v4-race.js").read_text()
HTML = Path("frontend/pages/v2-home.html").read_text()


def test_gap_label_matches_board():  # Acceptance: 3:20 · 9 s/km (gap 200 s, 9 s/km)
    assert rh._v4_gap_label(200, 9) == "3:20 · 9 s/km"
    assert rh._v4_gap_label(None, None) is None


def test_gap_bar_orders_goal_left_of_estimate():
    b = rh._v4_gap_bar(6900, 7100)  # goal 1:55:00, est 1:58:20
    assert b["goal_pct"] < b["est_pct"] and 0 < b["goal_pct"] and b["est_pct"] < 100
    assert b["from_pct"] == b["goal_pct"] and b["to_pct"] == b["est_pct"]
    assert rh._v4_gap_bar(None, 7100) is None


def test_ring_and_distance_name():
    assert rh._v4_ring_pct(8) == round(100 * (1 - 8 / 28))
    assert rh._v4_ring_pct(90) == 0 and rh._v4_ring_pct(0) == 100
    assert rh._v4_distance_name(21.0975, "21.1") == "Half marathon"
    assert rh._v4_distance_name(10.0, "10") == "10 km"


def test_checklist_from_plan():
    out = rh._v4_race_checklist("Bangsaen21", [{"name": "Light strength", "date": "2026-12-14"}], 110, rh.date(2026, 12, 12))
    assert out[0]["text"] == "Bangsaen21 week target 110 TSS (race not included)" and out[1]["text"] == "Light strength Mon 14"


def test_page_wiring_and_rules():
    assert "home-v4-race.js" in HTML
    assert 'id="next-race"' in HTML
    assert not re.search(r"Math\.|parseFloat|\* *100|/ *60", JS)  # no calculation in the browser
    assert not re.search(r"\b(alert|confirm|prompt)\(", JS)
    assert "RaceLink.open" in JS and "raceId" in JS  # #2186: the one helper builds the Season URL
