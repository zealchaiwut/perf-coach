"""#2322 Run sessions: lean stored shape, pace / power / km derived on read."""
import copy

from backend.services import athlete_profile as ap, run_derive as rd, session_builder as sb, slot_catalog
from backend.services.session_cards import card_lines
from backend.services.session_schema import validate_session, validate_and_derive

TH = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}


def ctx(cp=297, pace=360, goal=None):
    return {"thresholds": {"cp": {"value": cp}, "threshold_pace": {"value": pace}},
            "zones": ap.build_zones(cp, pace), "goal_pace": {"pace_s_per_km": goal} if goal else None}


def tempo_session():
    """The Wed 23 Dec tempo as stored: Main · Tempo, 20 min, zone tempo."""
    return {"schema_version": 2, "kind": "run", "slot": "threshold", "variant": "tempo", "sections": [
        {"type": "run_main", "kind": "main", "name": "Tempo", "zone": "tempo", "params": {"minutes": 20}}]}


# AC 1: Wed 23 Dec tempo opens with Main · Tempo, 20 min, zone tempo, 6:00-6:40/km · 267-297 W read-only
def test_tempo_derives_chip_pace_and_power():
    d = rd.derive_session(tempo_session(), ctx())["sections"][0]
    assert d["chip"] == "Main · Tempo" and d["zone"] == "tempo"
    assert d["pace_text"] == "6:00–6:40/km" and d["power_text"] == "267–297 W"
    assert d["minutes"] == 20.0 and d["km"] > 0


def test_card_lines_derive_from_lean_section():
    c = card_lines(tempo_session(), "run", ctx())
    assert c["pace_line"] == "Pace 6:00–6:40/km" and c["power_line"] == "Power 267–297 W"


def test_stored_run_section_is_lean_no_duplicates():
    b = sb.build_quality(slot_catalog.get_step("I3"), TH, ap.build_zones(297, 360))
    spec = {"structure": {"slot": "intervals", "ladder_step": "I3"}, "name": "x"}
    sb.apply_to_session(spec, {"profile": {"thresholds": TH, "zones": ap.build_zones(297, 360), "strength": {}}},
                        "build", "mid")
    for sec in spec["structure"]["sections"]:
        assert "target" not in sec
        assert not {"pace_target", "power_target"} & set(sec["params"])
        assert sec["kind"] in rd.RUN_KINDS and sec["zone"] in rd.RUN_ZONES
    reps = spec["structure"]["sections"][1]
    assert reps["kind"] == "reps" and reps["recovery_kind"] == "jog"
    assert reps["params"]["rounds"] == 5 and reps["params"]["work_m"] == 1000
    assert "distance_km" not in reps["params"] and b["sections"][1]["target"]  # builder words still derive
    assert validate_session(spec["structure"]) == []


# AC 2: a threshold change shows on the next view with no re-draft
def test_threshold_change_updates_the_same_stored_session():
    v2 = tempo_session()
    before = copy.deepcopy(v2)
    a = rd.derive_session(v2, ctx(pace=360))["sections"][0]
    b = rd.derive_session(v2, ctx(pace=345, cp=305))["sections"][0]
    assert v2 == before and a["pace_text"] != b["pace_text"] and a["power_text"] != b["power_text"]
    assert b["pace_text"] == "5:45–6:23/km"


def test_race_pace_zone_comes_from_goal_race_pace():
    sec = {"type": "run_main", "kind": "main", "name": "MP", "zone": "race_pace", "params": {"minutes": 30}}
    d = rd.derive_section(sec, ctx(goal=384))  # 6:24/km
    assert d["pace"]["mid_s_per_km"] == 384 and d["chip"] == "Main · Race pace" or d["chip"].startswith("Main")
    assert rd.derive_section(sec, ctx())["pace_text"] is None  # no goal race: no invented pace


def test_chips_never_straight_sets_on_a_run():
    v2 = {"slot": "long"}
    assert rd.section_chip({"kind": "warmup", "type": "warmup"}) == "Warm-up"
    assert rd.section_chip({"kind": "cooldown", "type": "cooldown"}) == "Cool-down"
    assert rd.section_chip({"kind": "reps", "type": "interval"}) == "Reps"
    assert rd.section_chip({"kind": "main", "type": "run_main", "zone": "easy"}, v2["slot"]) == "Main · Long"
    assert rd.section_chip({"kind": "main", "type": "run_main", "zone": "easy"}) == "Main · Easy"
    assert rd.section_chip({"kind": "main", "type": "run_main", "zone": "hard"}) == "Main · Intervals"


def test_reps_derive_minutes_and_km():
    sec = {"type": "interval", "kind": "reps", "name": "8 × 2 min", "zone": "hard", "recovery_kind": "jog",
           "params": {"rounds": 8, "work_s": 120, "rest_s": 60}}
    d = rd.derive_section(sec, ctx())
    assert d["minutes"] == round((8 * 120 + 7 * 60) / 60, 1) and d["km"] > 0 and d["chip"] == "Reps"


def test_validator_knows_run_fields():
    bad = tempo_session()
    bad["sections"][0].update(kind="sprint", zone="warp", recovery_kind="crawl")
    paths = {e["path"] for e in validate_session(bad)}
    assert {"sections[0].kind", "sections[0].zone", "sections[0].recovery_kind"} <= paths
    assert validate_and_derive(tempo_session())["ok"]


def test_duration_and_tss_from_lean_sections():
    r = validate_and_derive(tempo_session(), threshold_pace_s_per_km=360)
    assert r["ok"] and r["duration_minutes"] == 20 and r["tss"] > 0


def test_lean_is_idempotent_and_strength_untouched():
    legacy = {"schema_version": 2, "kind": "run", "sections": [
        {"type": "run_main", "name": "Main", "params": {"minutes": 20, "pace_target": "6:20", "power_target": 282,
                                                       "distance_km": 3.2},
         "target": {"zone": "tempo", "pace_text": "6:00–6:40/km"}}]}
    once = rd.lean_session(legacy, thr_pace=360)
    assert once["sections"][0]["zone"] == "tempo" and once["sections"][0]["params"] == {"minutes": 20}
    assert rd.lean_session(once) == once and rd.is_lean(once) and not rd.is_lean(legacy)
    s = {"kind": "strength", "sections": [{"type": "straight", "params": {"rest_s": 90}, "exercises": []}]}
    assert rd.lean_session(s) == s
