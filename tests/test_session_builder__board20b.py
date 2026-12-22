"""#2277 rework: 18-24 Jan 2027 (target 329, mid build) drafted from the owner's thresholds and day roles
matches board 20b day by day; strength uses T-2 tagged templates (fallback only when untagged); the long-run
why never contradicts the number."""
from datetime import date

from backend.services import athlete_profile as ap, session_builder as sb, slot_catalog
from backend.services.week_draft import build_stage, draft_week

WS = date(2027, 1, 18)
ROLES = ["strength", "strength", "quality", "run", "rest", "run", "long"]  # the owner's Days by role


def _ctx(tagged=None, recent=146):
    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    prof = {"thresholds": th, "zones": ap.build_zones(297, 360),
            "history": {"longest_run_4w": {"minutes": recent}}, "strength": {},
            "inputs": {"checkin": None, "pain_flags": []}}
    return {"profile": prof, "ladder_state": {"intervals": "I3", "threshold": "T3"}, "history": [],
            "tsb": None, "today": date(2026, 12, 21), "strength_templates": sb.templates_from_tagged(tagged)}


def _week(**kw):
    return draft_week(WS, phase="build", training_tss=329, target_tss=329, stage="mid", threshold_pace=360,
                      settings={"day_roles": ROLES}, rest_days=[0, 4], layer2=_ctx(**kw), weeks_to_a=6)


def _by_day(week):
    out = {}
    for s in week:
        out.setdefault((s["planned_date"] - WS).days, []).append(s)
    return out


def test_board_20b_day_by_day():
    d = _by_day(_week())
    names = lambda i: [(s["session_type"], s["name"]) for s in d.get(i, []) if s["session_type"] != "rest"]
    assert names(0) == []                                                  # Mon rest
    mon = {s["session_type"]: s for s in d[1]}
    assert mon["run"]["name"] == "5 × 1 km" and mon["run"]["structure"]["ladder_step"] == "I3"   # Tue I3
    assert mon["strength"]["name"].startswith("Strength B")                                       # + Strength B
    thu = {s["session_type"]: s for s in d[3]}
    assert thu["run"]["name"] == "2 × 15 min tempo"                                                # Thu T3
    assert not any(s["session_type"] == "plyo" for s in d[3])
    assert d.get(2) is None or all(s["session_type"] == "rest" or s["name"].startswith("Easy") for s in d[2])
    sat = {s["session_type"]: s for s in d[5]}
    assert sat["run"]["name"].startswith("Easy") and sat["plyo"]["structure"]["ladder_step"] == "P2"
    sun = d[6][0]
    assert sun["structure"]["slot"] == "long" and sun["name"].startswith("Long ")


def test_hard_days_spaced_and_no_quality_before_long():
    d = _by_day(_week())
    hard = sorted(i for i, ss in d.items() for s in ss if (s["structure"] or {}).get("slot")
                  in ("intervals", "threshold", "race_pace", "long"))
    assert all(b - a >= 2 for a, b in zip(hard, hard[1:])) and 5 not in hard


def test_paces_and_powers_from_owner_thresholds():
    iv = next(s for s in _week() if s["structure"].get("slot") == "intervals")
    from backend.services import run_derive as rd
    sec = iv["structure"]["sections"][1]
    assert "target" not in sec  # #2322 derived on read, never stored
    t = rd.derive_section(sec, {"thresholds": {"cp": {"value": 297}, "threshold_pace": {"value": 360}}, "zones": ap.build_zones(297, 360)})
    assert t["power"]["min_w"] >= 297 and t["pace"]["mid_s_per_km"] < 360


def test_long_why_never_contradicts_the_minutes():
    long = next(s for s in _week() if s["structure"].get("slot") == "long")
    mins, why = long["structure"]["duration_minutes"], long["structure"]["why"]
    assert why.startswith("Recent longest 146 min")
    if mins < 146:
        assert "+" not in why and f"{mins} min" in why
    else:
        assert f"+{round((mins / 146 - 1) * 100)}%" in why


def test_build_stage_late_build_and_peak_are_one_block():
    w = [{"week_start": date(2027, 1, 11), "phase": "build"}, {"week_start": WS, "phase": "build"},
         {"week_start": date(2027, 1, 25), "phase": "peak"}, {"week_start": date(2027, 2, 1), "phase": "peak"}]
    assert build_stage(w, date(2027, 1, 11)) == "early" and build_stage(w, WS) == "mid"


def _tagged():
    sec = [{"type": "straight", "exercises": [{"name": "Tagged press", "sets": [{"reps": 5, "rpe": 8}] * 3}]}]
    return {"strength_b": {"duration_minutes": 35, "target_tss": 22, "sections": sec, "name": "My B day"}}


def test_strength_uses_tagged_template_when_present():
    sb_ = next(s for s in _week(tagged=_tagged()) if s["session_type"] == "strength" and "B" in s["structure"]["variant"])
    names = [e["name"] for sec in sb_["structure"]["sections"] for e in sec["exercises"]]
    assert names == ["Tagged press"]


def test_strength_falls_back_only_when_no_tagged_template():
    wk = _week(tagged=_tagged())
    a = next(s for s in wk if s["session_type"] == "strength" and s["structure"]["variant"] == "A_lower")
    names = [e["name"] for sec in a["structure"]["sections"] for e in sec["exercises"]]
    assert "Back squat" in names  # no strength_a tag -> FALLBACK_STRENGTH for that variant
    assert sb.build_strength("A_lower", "build", None, None)["sections"][0]["exercises"][0]["name"] == \
        slot_catalog.FALLBACK_STRENGTH["A_lower"]["exercises"][0]["name"]
