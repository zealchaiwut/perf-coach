"""#2277 T-1: runs get pace + power ranges from the owner's thresholds; distance = minutes / mid pace."""
from backend.services import athlete_profile as ap, session_builder as sb, slot_catalog

TH = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
ZONES = ap.build_zones(297, 360)


def test_zone_ranges_match_spec_table():
    t = sb.zone_target("threshold", TH, ZONES)
    assert (t["power"]["min_w"], t["power"]["max_w"]) == (297, 315)
    assert t["pace"]["slow_s_per_km"] == 360 and t["pace"]["fast_s_per_km"] == 340
    assert sb.zone_target("tempo", TH, ZONES)["power"]["min_w"] == 267


def test_board_titles():
    assert sb.ladder_title(slot_catalog.get_step("I3")) == "5 × 1 km"
    assert sb.ladder_title(slot_catalog.get_step("T3")) == "2 × 15 min tempo"
    assert sb.build_easy(45, TH, ZONES)["title"] == "Easy 45 min"
    assert sb.build_long("long_easy", 120, TH, ZONES)["title"] == "Long 120 min"


def test_intervals_session_has_ranges_and_distance():
    b = sb.build_quality(slot_catalog.get_step("I3"), TH, ZONES)
    kinds = [s["type"] for s in b["sections"]]
    assert kinds == ["warmup", "interval", "cooldown"]
    work = b["sections"][1]
    assert work["params"]["rounds"] == 5 and work["target"]["power"]["min_w"] >= 315
    assert work["target"]["pace_text"] and work["target"]["power_text"]
    wu = b["sections"][0]["target"]
    assert wu["km"] == round(15 * 60 / wu["pace"]["mid_s_per_km"], 2)  # minutes ÷ mid pace, warm-up included
    parts = sum(x["target"]["km"] or 0 for x in (b["sections"][0], b["sections"][2]))
    work_km = work["target"]["km"] * 5
    assert abs(work_km - 5.0) < 0.3  # 5 x 1 km of work at the mid pace
    assert parts + work_km < b["km"] < parts + work_km + 1.5  # + jog recoveries


def test_no_thresholds_no_ranges_no_crash():
    b = sb.build_quality(slot_catalog.get_step("T3"), {}, None)
    assert b["sections"][1]["target"]["pace"] is None
