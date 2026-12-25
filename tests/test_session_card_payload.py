"""#2279 session card lines and the check line come from the stored session (one owner for board and phone)."""
from backend.services import session_builder as sb, slot_catalog as sc
from backend.services.session_cards import card_lines
from backend.services.week_checks import check_line

TH = {"threshold_pace": {"value": 360}, "cp": {"value": 297}}


def _quality_v2():
    step = sc.get_step(sc.ladder("threshold")[0] if not isinstance(sc.ladder("threshold")[0], dict) else sc.ladder("threshold")[0]["id"])
    b = sb.build_quality(step, TH)
    return {"kind": "run", "sections": b["sections"], "slot": "threshold", "ladder_step": step["id"], "why": "T1 step"}


def test_run_card_has_pace_then_power_rpe_and_structure():
    c = card_lines(_quality_v2(), "run")
    assert c["pace_line"].startswith("Pace ") and "/km" in c["pace_line"]
    assert c["power_line"].endswith(" W") and c["power_line"].startswith("Power ")
    assert c["rpe_line"].startswith("RPE ")
    assert "warm-up 15 min" in c["structure_line"] and "cool-down 10 min" in c["structure_line"]
    assert c["slot"] == "threshold" and c["why"] == "T1 step"


def test_strength_card_rows_are_sets_reps_rpe():
    b = sb.build_strength("A_lower", "build", None)
    c = card_lines({"kind": "strength", "sections": b["sections"], "why": "w"}, "strength")
    assert c["strength_rows"] and all("×" in r["text"] for r in c["strength_rows"])
    assert any("@ RPE" in r["text"] for r in c["strength_rows"])
    assert c["pace_line"] is None


def test_strength_last_logged_set_is_carried_for_grey_text():
    b = sb.build_strength("A_lower", "build", {"back squat": {"kg": 80, "reps": 5, "rpe": 8}})
    c = card_lines({"kind": "strength", "sections": b["sections"]}, "strength")
    assert any(r["last"] and "80" in r["last"] for r in c["strength_rows"])


def test_missing_session_never_raises():
    assert card_lines(None)["pace_line"] is None


def test_check_line_has_all_five_checks():
    items = [{"duration_min": 60, "status": "planned"}] * 3
    cl = check_line(hard_days={"ok": True, "hours_apart": 48}, long_run_share={"ok": True, "share": 0.25, "max": 0.3},
                    strength_kept=1, strength_drafted=1, strength_target=2,
                    intensity={"z1": 80, "z2": 15, "z3": 5, "ok": True, "target": {"z1": 80, "z2": 15, "z3": 5}},
                    items=items, hours_available=8)
    keys = [c["key"] for c in cl]
    assert keys == ["hard_days", "long_run_share", "strength", "intensity", "hours"]
    by = {c["key"]: c for c in cl}
    assert by["strength"]["text"] == "1 of 2 strength · 1 drafted" and not by["strength"]["ok"]
    assert by["hours"]["text"] == "3 h 00 of 8 h 00 planned" and by["hours"]["ok"]
    assert by["hard_days"]["text"] == "Hard days 48 h apart"


def test_hours_over_available_fails():
    cl = check_line(hard_days={"ok": True}, long_run_share={"ok": True}, strength_kept=2, strength_drafted=0,
                    strength_target=2, intensity=None, items=[{"duration_min": 600}], hours_available=8)
    assert {c["key"]: c for c in cl}["hours"]["ok"] is False
