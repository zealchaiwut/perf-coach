"""#2277 T-1: feedback rules apply on two in a row; missed sessions are skipped, never made up."""
from datetime import date

from backend.services import session_builder as sb


def h(slot="threshold", rpe=None, planned=6, **kw):
    return {"slot": slot, "rpe": rpe, "planned_rpe": planned, **kw}


def test_single_bad_session_triggers_nothing():
    fb = sb.feedback_rules([h(rpe=9), h(rpe=6)])
    assert fb["easy_scale"] == 1.0 and not fb["quality_repeat"] and not fb["reasons"]


def test_rpe_two_above_twice_in_a_row_cuts_easy_and_repeats_quality():
    fb = sb.feedback_rules([h(rpe=8), h("easy", rpe=6, planned=3)])
    assert 0.85 <= fb["easy_scale"] <= 0.90 and fb["quality_repeat"]


def test_rpe_rule_skips_missed_sessions():
    # newest first: bad, missed, bad -> the missed one is skipped, so the two bad ones are "in a row"
    fb = sb.feedback_rules([h(rpe=8), h(missed=True), h(rpe=8)])
    assert fb["quality_repeat"]
    # a good session between them breaks the run
    assert not sb.feedback_rules([h(rpe=8), h(rpe=6), h(rpe=8)])["quality_repeat"]


def test_long_rpe_or_cut_short_twice_repeats_length_no_race_pace():
    fb = sb.feedback_rules([h("long", rpe=8), h("long", cut_short=True)])
    assert fb["long_repeat"] and fb["no_race_pace"]
    assert not sb.feedback_rules([h("long", rpe=8), h("long", rpe=6)])["long_repeat"]
    # a missed long in between is skipped, not a break
    assert sb.feedback_rules([h("long", rpe=9), h("long", missed=True), h("long", rpe=8)])["no_race_pace"]


def test_missed_quality_repeats_step_missed_long_keeps_length():
    fb = sb.feedback_rules([h("intervals", missed=True), h("long", missed=True)])
    assert "intervals" in fb["repeat_slots"] and fb["long_repeat"]


def test_downgraded_counts_as_missed():
    assert "threshold" in sb.feedback_rules([h(downgraded=True)])["repeat_slots"]


def test_pain_feet_sleep_and_freshness():
    fb = sb.feedback_rules([], pain_flags=[{"area": "calf", "severity": "light"}])
    assert fb["no_plyo"] and fb["first_quality_easy"]
    assert sb.feedback_rules([], checkin={"feet": 2})["no_plyo"]
    assert sb.feedback_rules([], checkin={"motivation": "low"})["second_quality_easy"]
    assert sb.feedback_rules([], tsb=-30)["drop_hard_day"]
    assert not sb.feedback_rules([], tsb=-10)["drop_hard_day"]


def test_current_week_never_changes_automatically():
    ctx = {"profile": {"inputs": {"checkin": {"feet": 3}, "pain_flags": []}},
           "history": [h(rpe=9), h(rpe=9)], "tsb": -40}
    today = date(2026, 12, 21)  # Monday
    assert not sb.feedback_for_week(ctx, date(2026, 12, 21), today)["reasons"]
    assert sb.feedback_for_week(ctx, date(2026, 12, 28), today)["reasons"]
