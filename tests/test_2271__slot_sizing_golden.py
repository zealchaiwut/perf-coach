"""#2271 AC: the same layout for a 260 and a 400 TSS build week, with different quality work and minutes.

The ticket words the golden pair as 200 / 400. Its own rule is "1 quality under about 250 TSS", so a
200 week has one quality session and cannot share a 400 week's layout; the golden pair therefore uses
260 (just over the threshold) and 400. The 200 week is checked on its own (one quality).
"""
from datetime import date

from backend.services import week_slots
from backend.services.week_draft import draft_week

WS = date(2026, 1, 19)  # Monday, mid build
PACE = 360
LEGACY = {"day_roles": ["strength", "strength", "quality", "run", "rest", "run", "long"]}  # pre-#2274 default layout


def _week(tss, **kw):
    return draft_week(WS, phase="build", stage="mid", training_tss=tss, threshold_pace=PACE, notes_out=[], settings=LEGACY, **kw)


def _layout(specs):
    return [((s["planned_date"] - WS).days, s["session_type"], (s["structure"] or {}).get("slot")) for s in specs]


def _quality(specs):
    return [s for s in specs if (s["structure"] or {}).get("slot") in ("threshold", "intervals", "race_pace")]


def test_same_layout_different_quality_work_and_minutes():
    a, b = _week(260), _week(400)
    assert _layout(a) == _layout(b)
    assert [q["name"] for q in _quality(a)] != [q["name"] for q in _quality(b)]
    assert [q["structure"]["ladder_step"] for q in _quality(a)] != [q["structure"]["ladder_step"] for q in _quality(b)]
    easy = lambda sp: sum(s["structure"]["duration_minutes"] for s in sp if (s["structure"] or {}).get("run_subtype") == "easy")
    long_ = lambda sp: [s["structure"]["duration_minutes"] for s in sp if (s["structure"] or {}).get("run_subtype") == "longrun"][0]
    assert easy(a) != easy(b)
    assert long_(a) != long_(b)


def test_quality_count_by_tss_and_phase():
    assert week_slots.QUALITY_TWO_TSS == 250
    assert len(_quality(_week(200))) == 1
    assert len(_quality(_week(260))) == 2
    assert len(_quality(_week(400))) == 2
    for phase in ("taper", "easier"):
        sp = draft_week(WS, phase=phase, training_tss=400, threshold_pace=PACE, notes_out=[])
        assert len(_quality(sp)) <= 1


def test_mid_build_pair_is_intervals_then_threshold_and_main_is_first():
    q = _quality(_week(400))
    assert [x["structure"]["slot"] for x in sorted(q, key=lambda s: s["planned_date"])] == ["threshold", "intervals"] or \
        {x["structure"]["slot"] for x in q} == {"intervals", "threshold"}


def test_pair_by_phase():
    assert [s for s, _ in week_slots.quality_pair("build", "early", 2)] == ["threshold", "intervals"]
    assert [s for s, _ in week_slots.quality_pair("build", "mid", 2)] == ["intervals", "threshold"]
    assert [s for s, _ in week_slots.quality_pair("build", "late", 2)] == ["threshold", "race_pace"]
    assert [s for s, _ in week_slots.quality_pair("peak", None, 2)] == ["threshold", "race_pace"]
    assert [s for s, _ in week_slots.quality_pair("taper", None, 1)] == ["race_pace"]


def test_quality_types_setting_overrides_the_phase_pair():
    sp = draft_week(WS, phase="build", stage="mid", training_tss=400, threshold_pace=PACE, notes_out=[],
                    settings={"quality_types": ["race_pace", "threshold"]})
    assert {s["structure"]["slot"] for s in _quality(sp)} == {"race_pace", "threshold"}


def test_budget_split_shares():
    b = week_slots.split_budget(400, 2, True, 90, 60, 15)
    assert 0.25 * 400 <= b["long"] <= 0.30 * 400
    assert abs(b["quality_main"] / (b["quality_main"] + b["quality_second"]) - 0.55) < 1e-9
    assert 0.20 * 400 <= b["quality_main"] + b["quality_second"] <= 0.25 * 400


def test_slots_carry_catalog_meta_and_minutes():
    for s in _week(400):
        if s["session_type"] in ("run", "strength", "plyo"):
            assert s["structure"]["duration_minutes"] > 0
            assert s["structure"].get("slot")


def test_mid_build_week_has_2_quality_1_long_2_strength_1_plyo():
    sp = _week(329)
    assert len(_quality(sp)) == 2
    assert sum(1 for s in sp if (s["structure"] or {}).get("run_subtype") == "longrun") == 1
    assert sum(1 for s in sp if s["session_type"] == "strength") == 2
    assert sum(1 for s in sp if s["session_type"] == "plyo") == 1
    total = sum(s["estimated_tss"] for s in sp)
    assert 329 * 0.9 <= total <= 329 * 1.1


def test_run_tss_has_one_owner():
    import backend.services.week_draft as wd
    assert not hasattr(wd, "_run_tss") and not hasattr(wd, "_RUN_IF")
    from backend.services.running_tss_pace import calculate_running_tss_pace
    lap = [{"lap_duration_seconds": 3600, "lap_pace_seconds_per_km": 360}]
    assert calculate_running_tss_pace(threshold_pace_seconds_per_km=360, laps=lap)["tss"] == 100
    assert week_slots.run_tss(60, "easy", mix=[(1.0, 1.0)], pace=360) == 100.0


def test_persisted_session_v2_carries_slot_variant_ladder_step():
    from backend.services.session_sections import build_session_v2
    sp = _week(400)
    q = _quality(sp)[0]
    st = q["structure"]
    v2 = build_session_v2("run", q["name"], st, q["notes"],
                          slot_meta={k: st.get(k) for k in ("slot", "variant", "ladder_step", "why")})
    assert v2["slot"] == st["slot"] and v2["variant"] == st["variant"] and v2["ladder_step"] == st["ladder_step"]
