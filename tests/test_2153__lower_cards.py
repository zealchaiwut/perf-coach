"""#2153 K-6: lower cards payload shaping + static contracts. In-process only."""
import re
from pathlib import Path

from backend.services.home_kpi_lines import anchors_card, load_card, results_card, signal_card, trend_card

JS = Path("frontend/js/home-v4-lower.js").read_text()
CSS = Path("frontend/css/home-v4-lower.css").read_text()
HTML = Path("frontend/pages/v2-home.html").read_text()


def ax(name, score, focus=False):
    return {"axis": name, "label": name.title(), "score_display": score, "never_measured": score is None, "focus": focus}


def test_radar_no_data_axes_listed_and_focus_moved():  # Acceptance: no-data axes off the shape, focus orange, moved +n
    radar = {"axes": [ax("endurance", 54), ax("speed", 54), ax("economy", 28, True), ax("strength", 23), ax("mobility", None), ax("durability", None)]}
    rows = [{"axis": "strength", "status": "raised", "delta": 1.0}]
    c = signal_card(radar, {"axis": "economy", "advice": "Plyo."}, rows, {"endurance": 50})
    assert c["no_data"] == ["Mob", "Dur"]
    by = {a["axis"]: a for a in c["axes"]}
    assert by["mobility"]["now"] is None and by["economy"]["focus"] and by["strength"]["moved"] == "+1"
    assert by["endurance"]["last"] == 50 and c["focus"]["advice"] == "Plyo."


def test_load_card_ratio_marker_and_advice():
    lb = {"ratio": 0.97, "band": "productive", "guidance": "g", "debug": {"lower_bound": 0.8, "upper_bound": 1.3, "high_bound": 1.5}}
    c = load_card(lb, [{"ratio": 0.9}, {"ratio": None}, {"ratio": 1.0}], {"easy": 3, "quality": 3, "by_subtype": {}}, "Bangsaen21")
    assert c["ratio_label"] == "0.97" and 30 < c["marker_pct"] < 50 and c["trend"] == [0.9, 1.0]
    assert c["runs_label"] == "3 easy · 3 quality" and "add one easy before Bangsaen21" in c["advice"]


def test_trend_bars_current_striped_and_races():
    wl = {"weeks": [{"week_start": "2026-11-30", "tss_total": 400.0}, {"week_start": "2026-12-07", "tss_total": 100.0, "is_current_week": True}],
          "block_average": {"tss_total": 250, "distance_km": 38}}
    c = trend_card(wl, {"weeks": [{"week_start": "2026-11-30", "actual_seconds": 3600, "actual_label": "1:00", "state": "done", "race_role": "a"}]},
                   {"done_tss": 107, "km": 11.8})
    assert c["bars"][0]["pct"] == 100 and c["bars"][1]["cur"] and c["ladder"][0]["race"]
    assert c["avg_label"] == "avg 250 · km avg 38" and c["foot"] == "This week so far 107 TSS · 11.8 km."


def test_anchors_and_results():
    a = anchors_card({"anchors": [{"label": "Back squat", "best_e1rm_kg": 82}, {"label": "Calf", "best_e1rm_kg": 40}], "change_kg": 2.0,
                      "history": [{"best_e1rm_kg": 80}, {"best_e1rm_kg": None}, {"best_e1rm_kg": 82}]}, None)
    assert a["first"]["change"] == "↑2" and a["first"]["trend"] == [80, 82] and a["others"][0]["label"] == "Calf"
    r = results_card([{"name": "Saucony 10K", "race_date_label": "25 Oct", "distance_label": "10.3", "chip_time_sec": 3874}], {"season_line": []})
    assert r["rows"][0]["time"] == "1:04:34" and r["rows"][0]["meta"] == "25 Oct · 10.3 km"


def test_static_contracts():
    assert "home-v4-lower.js" in HTML and 'id="signal"' in HTML
    assert not re.search(r"Math\.(round|floor|ceil)|\b(alert|confirm|prompt)\(", JS)
    assert "font:700 15px" in CSS and not re.search(r"font-size:(\d|10)px", CSS)
    assert len(JS.encode()) < 30000 and len(CSS.encode()) < 3000
