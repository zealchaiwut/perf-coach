"""#2151 K-4: This week strip. Pure payload shaping + static contracts, in-process only."""
import re
from datetime import date
from pathlib import Path

from backend.services.home_kpi_lines import strip_color_key, week_strip_payload

JS = Path("frontend/js/home-v4-week.js").read_text()
HTML = Path("frontend/pages/v2-home.html").read_text()


def it(i, d, name, kind, tss, sub=None, **kw):
    return {"id": i, "kind": kind, "name": name, "tss": tss, "estimated_tss": tss, "status": "done", "run_subtype": sub, **kw}


def board():
    items = {"2026-12-08": [it("a", 0, "Evening Run", "run", 36, "easy"), it("b", 0, "Night Workout", "strength", 9)],
             "2026-12-10": [it("c", 0, "Afternoon Workout", "strength", 12), it("d", 0, "Afternoon Run", "run", 50, "interval")],
             "2026-12-13": [it("e", 0, "Adda Half", "race", 121, "race", priority="C")]}
    days = [{"date": date(2026, 12, 7 + k).isoformat(), "items": items.get(date(2026, 12, 7 + k).isoformat(), [])} for k in range(7)]
    return {"week_start": "2026-12-07", "days": days,
            "totals": {"done_tss": 107, "target_tss": 196, "km": 11.8}, "view": {"race_planned_tss": 121}}


def test_header_matches_board():  # Acceptance: 7-13 Dec, 107 / 196 TSS, 11.8 km, race 121 apart
    w = week_strip_payload(board(), date(2026, 12, 12))
    assert w["range_label"] == "7 – 13 Dec" and w["done_tss"] == 107 and w["target_tss"] == 196
    assert w["km"] == 11.8 and w["race_apart"] == 121 and w["pct"] == 55


def test_sessions_and_tss_match_week_board():
    w = week_strip_payload(board(), date(2026, 12, 12))
    assert [(s["name"], s["tss"]) for s in w["sessions"]] == [
        ("Evening Run", 36), ("Night Workout", 9), ("Afternoon Workout", 12), ("Afternoon Run", 50), ("Adda Half", 121)]
    assert [len(d["sessions"]) for d in w["days"]] == [0, 2, 0, 2, 0, 0, 1]
    assert [d["today"] for d in w["days"]] == [False] * 5 + [True, False]
    assert w["sessions"][-1]["label"] == "Adda Half · C"


def test_colour_keys():
    assert strip_color_key({"kind": "race"}) == "race"
    assert strip_color_key({"kind": "strength"}) == "strength"
    assert strip_color_key({"kind": "run", "run_subtype": "interval"}) == "quality"
    assert strip_color_key({"kind": "run", "run_subtype": "easy"}) == "easy"


def test_empty_board():
    assert week_strip_payload({"days": []}, date(2026, 12, 12)) == {"sessions": [], "days": []}


def test_page_wiring_and_rules():
    assert "home-v4-week.js" in HTML and 'id="week"' in HTML
    assert not re.search(r"Math\.|parseFloat|\* *100|/ *60", JS)
    assert not re.search(r"\b(alert|confirm|prompt)\(", JS)
    assert "V2SessionDrawer" in JS and "/v2/training/plan?week=" in JS
