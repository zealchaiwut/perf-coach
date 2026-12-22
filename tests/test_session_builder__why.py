"""#2277 T-1: drafted week (18-24 Jan 2027, target 329, mid build) matches board 20b with personal numbers."""
from datetime import date

from backend.services import athlete_profile as ap
from backend.services.week_draft import draft_week

WS = date(2027, 1, 18)


def _ctx():
    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    prof = {"thresholds": th, "zones": ap.build_zones(297, 360),
            "history": {"longest_run_4w": {"minutes": 110}}, "strength": {},
            "inputs": {"checkin": None, "pain_flags": []}}
    return {"profile": prof, "ladder_state": {"intervals": "I3", "threshold": "T3"}, "history": [],
            "tsb": None, "today": date(2026, 12, 21)}


def _week():
    return draft_week(WS, phase="build", training_tss=329, target_tss=329, stage="mid",
                      threshold_pace=360, layer2=_ctx(), weeks_to_a=6)


def test_week_structure_and_personal_numbers():
    by_slot = {}
    for s in _week():
        by_slot.setdefault(s["structure"].get("slot"), []).append(s)
    iv = by_slot["intervals"][0]
    assert iv["name"] == "5 × 1 km" and iv["structure"]["ladder_step"] == "I3"
    th = by_slot["threshold"][0]
    assert th["name"] == "2 × 15 min tempo"
    from backend.services import run_derive as rd
    sec = iv["structure"]["sections"][1]
    assert "target" not in sec and "pace_target" not in sec["params"]  # #2322
    work = rd.derive_section(sec, {"thresholds": {"cp": {"value": 297}, "threshold_pace": {"value": 360}}, "zones": ap.build_zones(297, 360)})
    assert work["power"]["min_w"] == 315 and work["pace_text"]
    assert by_slot["long"][0]["name"].startswith("Long ")
    assert by_slot["plyo"][0]["structure"]["ladder_step"] == "P2"
    assert by_slot["strength"][0]["structure"]["variant"] in ("A_lower", "B_upper_core")


def test_every_session_has_a_why():
    for s in _week():
        if s["session_type"] in ("run", "strength", "plyo") and s["structure"].get("slot"):
            assert s["structure"].get("why"), s["name"]


def test_long_why_names_recent_longest():
    long = next(s for s in _week() if s["structure"].get("slot") == "long")
    assert long["structure"]["why"].startswith("Recent longest 110 min")
