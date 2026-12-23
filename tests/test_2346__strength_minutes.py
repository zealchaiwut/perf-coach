"""#2346: strength minutes come from the exercises (session_schema is the one owner)."""
from pathlib import Path

from backend.services import session_builder as sb, slot_catalog, template_slots
from backend.services import session_schema as ss
from backend.services.session_type import derived_minutes


def _ex(name, n, **s):
    return {"name": name, "sets": [dict(s) for _ in range(n)]}


def _v2(*exs, extra=None, secs=None):
    sections = secs or [{"type": "straight", "params": {}, "exercises": list(exs)}]
    return {"kind": "strength", "schema_version": 2, "sections": sections, **(extra or {})}


OLD_A = _v2(_ex("Back squat", 3, reps=5, rpe=8), _ex("Romanian deadlift", 3, reps=6, rpe=7),
            _ex("Plank", 3, time_s=40))


def _fallback_v2(variant):
    f = template_slots.fallback_strength_spec(variant)
    return {"kind": "strength", "sections": f["sections"]}


def test_old_three_exercise_strength_a_is_about_32():  # AC5
    assert abs(ss.strength_minutes(OLD_A) - 32) <= 3


def test_fuller_strength_a_is_about_45():  # AC5 / AC4
    assert abs(ss.strength_minutes(_fallback_v2("A_lower")) - 45) <= 3


def test_other_basic_templates_match_table():  # AC4
    assert abs(ss.strength_minutes(_fallback_v2("B_upper_core")) - 40) <= 3
    assert 20 <= ss.strength_minutes(_fallback_v2("light")) <= 25


def test_basic_templates_match_exercise_table_and_have_no_fixed_numbers():  # AC4
    fs = slot_catalog.FALLBACK_STRENGTH
    assert [e["name"] for e in fs["A_lower"]["exercises"]] == [
        "Back squat", "Romanian deadlift", "Split squat", "Calf raise", "Plank"]
    assert [e["name"] for e in fs["B_upper_core"]["exercises"]][3:] == ["Dead bug", "Side plank"]
    assert [e["name"] for e in fs["light"]["exercises"]] == ["Split squat", "Calf raise", "Glute bridge", "Plank"]
    for v in fs.values():
        assert "duration_minutes" not in v and "target_tss" not in v
        assert all(sb._equipment_ok(e["name"]) for e in v["exercises"])


def test_warmup_8_with_heavy_lift_else_5_and_warmup_section_replaces():
    light = _v2(_ex("Calf raise", 1, reps=12, rpe=6))
    heavy = _v2(_ex("Back squat", 1, reps=5, rpe=8))
    assert ss.default_warmup_minutes(heavy) == 8 and ss.default_warmup_minutes(light) == 5
    with_wu = _v2(secs=[{"type": "warmup", "params": {"minutes": 3}, "exercises": []},
                        {"type": "straight", "params": {}, "exercises": heavy["sections"][0]["exercises"]}])
    base = ss.strength_minutes(heavy)
    assert ss.strength_minutes(with_wu) == base - 8 + 3 or abs(ss.strength_minutes(with_wu) - (base - 5)) <= 1


def test_rest_rules_and_section_rest_s_wins():
    heavy = _v2(_ex("Back squat", 1, reps=5, rpe=8))      # 8 warm-up + 15 + 150 + 60 s
    assert ss.strength_minutes(heavy) == round((480 + 15 + 150 + 60) / 60)
    other = _v2(_ex("Calf raise", 1, reps=12, rpe=7))     # 5 + 36 + 75 + 60 s
    assert ss.strength_minutes(other) == round((300 + 36 + 75 + 60) / 60)
    core = _v2(_ex("Plank", 1, time_s=40))                # 5 + 40 + 45 + 60 s
    assert ss.strength_minutes(core) == round((300 + 40 + 45 + 60) / 60)
    own = _v2(secs=[{"type": "straight", "params": {"rest_s": 30},
                     "exercises": [_ex("Back squat", 1, reps=5, rpe=8)]}])
    assert ss.strength_minutes(own) == round((480 + 15 + 30 + 60) / 60)
    each = _v2(_ex("Split squat", 1, reps=8, rpe=7, side="each"))  # both sides count
    assert ss.strength_minutes(each) == round((300 + 48 + 75 + 60) / 60)


def test_typed_section_minutes_win_and_stored_only_without_sets():
    typed = _v2(secs=[{"type": "straight", "params": {"minutes": 30},
                       "exercises": [_ex("Back squat", 3, reps=5, rpe=8)]}])
    assert ss.strength_minutes(typed) == round((480 + 1800) / 60)
    no_sets = {"kind": "strength", "duration_minutes": 50, "sections": [
        {"type": "straight", "params": {}, "exercises": [{"name": "Back squat"}]}]}
    assert ss.derive_duration_minutes(no_sets) == 50
    with_sets = dict(OLD_A, duration_minutes=45)
    assert ss.derive_duration_minutes(with_sets) == ss.strength_minutes(OLD_A)


def test_every_surface_uses_the_one_owner():  # AC1
    v2 = dict(OLD_A, duration_minutes=45)
    m = ss.strength_minutes(OLD_A)
    assert derived_minutes(v2) == m                       # drawer / week totals / editor sync
    r = ss.validate_and_derive(v2)
    assert r["ok"] and r["duration_minutes"] == m
    assert sum(x["minutes"] for x in r["sections"]) == m


def test_tss_follows_minutes_with_rpe_method():  # AC2
    r = ss.validate_and_derive(dict(OLD_A, target_rpe=7))
    assert r["tss"] == round(0.49 * (r["duration_minutes"] / 60) * 100)


def test_done_session_keeps_real_duration():  # AC3
    done = _v2(_ex("Back squat", 3, reps=5, rpe=8, done_reps=5, done_kg=80))
    done["duration_minutes"] = 61
    assert ss.strength_minutes(done) is None and ss.derive_duration_minutes(done) == 61


def test_draft_uses_calculated_minutes_and_tss():  # AC4
    built = sb.build_strength("A_lower", "build")
    m = ss.strength_minutes({"kind": "strength", "sections": built["sections"]})
    assert built["minutes"] == m and 40 <= m <= 55
    assert built["template_fallback"] is True
    spec = template_slots.fallback_strength_spec("A_lower")
    assert spec["duration_minutes"] == ss.strength_minutes({"kind": "strength", "sections": spec["sections"]})


def test_notice_link_for_users_who_can_tag_and_spec_documented():  # AC6, AC8
    js = Path("frontend/js/lib/session-drawer-view.js").read_text()
    assert "can_tag_templates" in js and "u.is_admin" not in js.split("function tplNotice")[1].split("function strengthPlanned")[0]
    assert "can_tag_templates" in Path("frontend/js/home-bundle.js").read_text()  # AC9 rebuilt
    spec = Path("docs/revamp/specs/drafting-v2-spec.md").read_text()
    assert "Strength time" in spec and "150 s" in spec
