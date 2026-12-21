"""#2282 T-6: one test per row of the drafting-v2 spec "Feedback rules" table, applied through draft_week.

Signals apply to the NEXT week's draft only; each adjusted slot carries its reason."""
from datetime import date

from backend.services import athlete_profile as ap
from backend.services import feedback_signals as fs
from backend.services.week_draft import draft_week

TODAY = date(2026, 12, 21)   # Monday of the current week
WS = date(2027, 1, 18)       # a later week: mid build, target 329


def ctx(history=None, checkin=None, pain=None, tsb=None):
    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    prof = {"thresholds": th, "zones": ap.build_zones(297, 360),
            "history": {"longest_run_4w": {"minutes": 110}}, "strength": {},
            "inputs": {"checkin": checkin, "pain_flags": pain or []}}
    return {"profile": prof, "ladder_state": {"intervals": "I3", "threshold": "T3"}, "history": history or [],
            "tsb": tsb, "today": TODAY}


def week(**kw):
    return draft_week(WS, phase="build", training_tss=329, target_tss=329, stage="mid", threshold_pace=360,
                      layer2=ctx(**kw), weeks_to_a=6)


def slots(specs, slot):
    return [s for s in specs if (s["structure"] or {}).get("slot") == slot]


def whys(specs):
    return " | ".join(str((s["structure"] or {}).get("why")) for s in specs)


def h(slot="threshold", rpe=None, planned=6, **kw):
    return {"slot": slot, "rpe": rpe, "planned_rpe": planned, **kw}


def test_baseline_has_no_adjustments():
    w = week()
    assert len(slots(w, "intervals")) == 1 and len(slots(w, "threshold")) == 1 and slots(w, "plyo")
    assert "Adjusted" not in whys(w)


def test_row1_rpe_two_over_twice_cuts_easy_and_repeats_quality_step():
    base_easy = [s["structure"]["duration_minutes"] for s in slots(week(), "easy")]
    w = week(history=[h(rpe=8), h("intervals", rpe=9, planned=7)])
    easy = [s["structure"]["duration_minutes"] for s in slots(w, "easy")]
    assert max(easy) < max(base_easy) and all(0.85 * b - 1 <= e for e, b in zip(sorted(easy), sorted(base_easy)))
    assert "Adjusted: RPE 2+ above plan" in whys(slots(w, "easy"))
    assert [s["structure"]["ladder_step"] for s in slots(w, "intervals")] == ["I3"]
    assert "Repeat I3" in slots(w, "intervals")[0]["structure"]["why"]


def test_row1_single_bad_session_changes_nothing():
    assert "Adjusted" not in whys(week(history=[h(rpe=9), h(rpe=6)]))


def test_row2_long_run_hard_or_cut_short_twice_repeats_length_no_race_pace():
    w = week(history=[h("long", rpe=8), h("long", cut_short=True)])
    long = slots(w, "long")[0]["structure"]
    assert long["variant"] != "long_race_pace" and "Adjusted: long run RPE 8+" in long["why"]
    assert slots(week(), "long")[0]["structure"]["variant"] == "long_race_pace"  # 6 weeks out, no signal


def test_row3_pain_note_no_plyo_first_quality_easy_strides_with_reason():
    pain = [{"area": "calf", "severity": "light", "origin": "Sat review"}]
    w = week(pain=pain)
    assert not slots(w, "plyo")
    assert len(slots(w, "intervals")) + len(slots(w, "threshold")) == 1  # first quality became easy
    strides = [s for s in slots(w, "easy") if s["structure"]["variant"] == "easy_strides"]
    assert strides and "Adjusted: calf note on Sat review" in strides[0]["structure"]["why"]


def test_row4_feet_two_no_plyo_light_calf_work():
    w = week(checkin={"feet": 2})
    assert not slots(w, "plyo")
    names = [e["name"] for s in slots(w, "strength") for e in s["structure"]["sections"][0]["exercises"]]
    assert "Calf raise (light)" in names
    assert "feet 2+" in whys(slots(w, "strength"))
    assert slots(week(checkin={"feet": 1}), "plyo")


def test_row5_poor_sleep_or_low_motivation_second_quality_easy_strides():
    for ci in ({"motivation": "low"}, {"bed_bucket": "0-2"}):
        w = week(checkin=ci)
        assert len(slots(w, "intervals")) + len(slots(w, "threshold")) == 1
        strides = [s for s in slots(w, "easy") if s["structure"]["variant"] == "easy_strides"]
        assert strides and "poor sleep or low motivation" in strides[0]["structure"]["why"]


def test_row6_tsb_very_low_one_fewer_hard_day():
    def hard(w):
        return len(slots(w, "intervals")) + len(slots(w, "threshold")) + len(slots(w, "long"))
    assert hard(week(tsb=-30)) == hard(week()) - 1
    assert hard(week(tsb=-20)) == hard(week())
    assert "freshness very low" in whys(slots(week(tsb=-30), "easy"))


def test_row7_run_type_corrected_lower_counts_as_missed_for_the_ladder():
    w = week(history=[h("intervals", downgraded=True)])
    assert "Repeat I3" in slots(w, "intervals")[0]["structure"]["why"]


def test_missed_quality_repeats_step_and_missed_long_keeps_length():
    w = week(history=[h("intervals", missed=True), h("long", missed=True)])
    assert slots(w, "intervals")[0]["structure"]["ladder_step"] == "I3"
    assert "Repeat" in slots(w, "long")[0]["structure"]["why"]


def test_current_week_is_never_changed_automatically():
    c = ctx(history=[h(rpe=9), h(rpe=9)], checkin={"feet": 3}, pain=[{"area": "calf", "severity": "real"}], tsb=-40)
    w = draft_week(TODAY, phase="build", training_tss=329, target_tss=329, stage="mid", threshold_pace=360, layer2=c)
    assert "Adjusted" not in whys(w) and slots(w, "plyo")


def test_one_collector_gathers_review_checkin_and_load_signals():
    c = ctx(history=[h(rpe=9)], checkin={"feet": 2}, pain=[{"area": "shin"}], tsb=-30)
    s = fs.collect_signals(c["profile"], c["history"], c["tsb"])
    assert set(s) == {"history", "checkin", "pain_flags", "tsb"} and s["tsb"] == -30 and s["checkin"]["feet"] == 2
    fb = fs.adjustments(c["profile"], c["history"], c["tsb"])
    assert fb["no_plyo"] and fb["drop_hard_day"] and fb["calf_work"]
