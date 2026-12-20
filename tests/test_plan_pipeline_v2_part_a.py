"""Plan pipeline v2 Part A — slot contract, validator, pattern fill (skeleton/budget/cache halves removed in #2257)."""
from __future__ import annotations

from datetime import date
from copy import deepcopy

import pytest

from backend.services.plan_slot import (
    SLOT_PROMPT_VERSION,
    fill_week_slots,
    generate_slot_content,
    stamp_session,
    strip_volunteered_pins,
    template_content_for_slot,
    validate_slot,
    build_week_ctx,
    _duration_within_tolerance,
)
from backend.services.plan_prefs_accessor import get_plan_prefs


# ── Fixtures ─────────────────────────────────────────────────────────────────

def _hist_sat_long(weeks: int = 8) -> list[tuple[int, str, float, float]]:
    """Synthetic history: Sat long, Tue/Thu strength, Wed easy."""
    rows = []
    for _ in range(weeks):
        rows.extend([
            (1, "strength", 45, 45),
            (2, "run", 40, 45),
            (3, "strength", 40, 40),
            (5, "run", 95, 120),  # Saturday long
        ])
    return rows


# ── Contract ──────────────────────────────────────────────────────────────────

def test_strip_volunteered_pins():
    raw = {
        "day_offset": 9,
        "workout_type": "plyo",
        "target_tss": 999,
        "duration_minutes": 12,
        "intent": "Easy jog",
        "blocks": [{"phase": "warmup", "duration_min": 10, "repeat": 1, "rest_min": 0, "target": "easy"}],
    }
    clean = strip_volunteered_pins(raw)
    assert "day_offset" not in clean
    assert "target_tss" not in clean
    assert clean["intent"] == "Easy jog"


def test_stamp_session_pins_win():
    slot = {
        "day_offset": 5,
        "workout_type": "run",
        "target_tss": 90,
        "duration_minutes": 110,
        "subtype": "long_run",
        "structure_hints": {"fueling": True},
        "locked": False,
    }
    content = {
        "day_offset": 0,
        "target_tss": 1,
        "intent": "Long aerobic",
        "blocks": [
            {"phase": "warmup", "duration_min": 15, "repeat": 1, "rest_min": 0, "target": "easy"},
            {"phase": "main", "duration_min": 80, "repeat": 1, "rest_min": 0, "target": "Z2 gel at 40"},
            {"phase": "cooldown", "duration_min": 15, "repeat": 1, "rest_min": 0, "target": "easy"},
        ],
        "source": "llm",
    }
    sess = stamp_session(slot, content)
    assert sess["day_offset"] == 5
    assert sess["target_tss"] == 90
    assert sess["duration_minutes"] == 110
    assert sess["intent"] == "Long aerobic"


# ── Validator ─────────────────────────────────────────────────────────────────

def _good_easy_blocks(dur=45):
    w = max(5, int(dur * 0.15))
    c = max(5, int(dur * 0.15))
    m = max(1, dur - w - c)
    return [
        {"phase": "warmup", "duration_min": w, "repeat": 1, "rest_min": 0, "target": "easy"},
        {"phase": "main", "duration_min": m, "repeat": 1, "rest_min": 0, "target": "easy Z2"},
        {"phase": "cooldown", "duration_min": c, "repeat": 1, "rest_min": 0, "target": "easy"},
    ]


def test_validate_run_pass_and_fail():
    slot = {"workout_type": "run", "duration_minutes": 45, "subtype": "easy_run", "structure_hints": {}}
    ok = {"intent": "Easy run", "blocks": _good_easy_blocks(45)}
    assert validate_slot(ok, slot) == []

    bad = {"intent": "Intervals VO2", "blocks": _good_easy_blocks(45)}
    errs = validate_slot(bad, slot)
    assert any("hard-intent" in e for e in errs)

    no_blocks = {"intent": "Easy", "blocks": None}
    assert any("blocks" in e for e in validate_slot(no_blocks, slot))


def test_validate_blocks_sum_tolerance_edges():
    assert _duration_within_tolerance(45, 45) is True
    assert _duration_within_tolerance(49, 45) is True   # within ±5 min floor
    assert _duration_within_tolerance(51, 45) is False
    # 10% of 100 = 10
    assert _duration_within_tolerance(110, 100) is True
    assert _duration_within_tolerance(111, 100) is False


def test_validate_long_run_fueling():
    slot = {
        "workout_type": "run",
        "duration_minutes": 110,
        "subtype": "long_run",
        "structure_hints": {"fueling": True},
    }
    blocks = _good_easy_blocks(110)
    bad = {"intent": "Long aerobic", "blocks": blocks}
    assert any("fueling" in e for e in validate_slot(bad, slot))
    good = {"intent": "Long run — take a gel at 40", "blocks": blocks}
    assert validate_slot(good, slot) == []


def test_validate_strength_pass_and_fail():
    slot = {"workout_type": "strength", "duration_minutes": 45, "subtype": "strength_lower"}
    exercises = [
        {"block": "Warm-up", "name": "Squat", "sets": 2, "reps": "10", "load": "bw"},
        {"block": "Heavy compound", "name": "Back squat", "sets": 4, "reps": "8", "load": "mod"},
        {"block": "Superset 1", "name": "RDL", "sets": 3, "reps": "10", "load": "mod"},
        {"block": "Accessories", "name": "Plank", "sets": 3, "reps": "40s", "load": "bw"},
    ]
    assert validate_slot({"intent": "Lower", "exercises": exercises}, slot) == []

    bad_label = deepcopy(exercises)
    bad_label[1]["block"] = "Upper body push"
    errs = validate_slot({"intent": "Lower", "exercises": bad_label}, slot)
    assert any("block label" in e for e in errs)

    too_few = exercises[:2]
    assert any("4–16" in e or "4-16" in e or "4–12" in e for e in validate_slot({"intent": "x", "exercises": too_few}, slot))


def test_validate_intent_max_140():
    slot = {"workout_type": "rest", "duration_minutes": 0, "subtype": "rest"}
    errs = validate_slot({"intent": "x" * 141}, slot)
    assert any("140" in e for e in errs)


# ── Pattern fill (planning LLM removed) ───────────────────────────────────────

def test_retry_bad_then_good_is_llm():
    """llm_call is ignored — fill_slot owns content (template without a DB)."""
    slot = {
        "day_offset": 2,
        "workout_type": "run",
        "target_tss": 40,
        "duration_minutes": 45,
        "subtype": "easy_run",
        "structure_hints": {},
        "locked": False,
    }
    week_ctx = build_week_ctx(facts={}, skeleton_slots=[slot])
    calls = {"n": 0}

    def llm(system, user):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"intent": "Intervals VO2 max", "blocks": _good_easy_blocks(45)}
        return {"intent": "Easy aerobic", "blocks": _good_easy_blocks(45)}

    out = generate_slot_content(week_ctx, slot, llm_call=llm)
    assert out["source"] in ("pattern", "template")
    assert calls["n"] == 0
    assert out.get("blocks")


def test_retry_two_bad_is_template():
    slot = {
        "day_offset": 2,
        "workout_type": "run",
        "target_tss": 40,
        "duration_minutes": 45,
        "subtype": "easy_run",
        "structure_hints": {},
        "locked": False,
    }
    week_ctx = build_week_ctx(facts={}, skeleton_slots=[slot])

    def llm(system, user):
        return {"intent": "Intervals VO2", "blocks": _good_easy_blocks(45)}

    out = generate_slot_content(week_ctx, slot, llm_call=llm)
    assert out["source"] in ("pattern", "template")
    assert out.get("blocks")


def test_failed_call_burns_a_try():
    slot = {
        "day_offset": 2,
        "workout_type": "run",
        "target_tss": 40,
        "duration_minutes": 45,
        "subtype": "easy_run",
        "structure_hints": {},
        "locked": False,
    }
    week_ctx = build_week_ctx(facts={}, skeleton_slots=[slot])
    calls = {"n": 0}

    def llm(system, user):
        calls["n"] += 1
        if calls["n"] == 1:
            return None  # failed/unparseable burns try
        return {"intent": "Easy aerobic", "blocks": _good_easy_blocks(45)}

    out = generate_slot_content(week_ctx, slot, llm_call=llm)
    assert out["source"] in ("pattern", "template")
    assert calls["n"] == 0
    assert out.get("blocks")


def test_two_failed_calls_template():
    slot = {
        "day_offset": 2,
        "workout_type": "run",
        "target_tss": 40,
        "duration_minutes": 45,
        "subtype": "easy_run",
        "structure_hints": {},
        "locked": False,
    }
    week_ctx = build_week_ctx(facts={}, skeleton_slots=[slot])

    def llm(system, user):
        return None

    out = generate_slot_content(week_ctx, slot, llm_call=llm)
    assert out["source"] in ("pattern", "template")
    assert out.get("blocks")


def test_prefs_accessor_defaults_without_store():
    p = get_plan_prefs(preferred_rest_days=[6], strength_emphasis="more", notes="keep easy")
    assert p["preferred_rest_days"] == [6]
    assert p["strength_emphasis"] == "more"
    assert p["notes"] == "keep easy"
    assert p["prefs_version"] == 0


def test_slot_prompt_version_constant():
    assert SLOT_PROMPT_VERSION.startswith("2026-")
