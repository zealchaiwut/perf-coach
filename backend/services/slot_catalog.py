"""Slot catalog (S-2): the 9 slot types, their variants, ladders and rules.

Pure data plus small helpers, no DB. Layer 1 places slots; layer 2 picks the
variant and ladder step. See docs/revamp/specs/drafting-v2-spec.md
("Slot types (9) and their variants", "Quality progression", "Strength").

Zones are the spec's bands: easy, steady, tempo, threshold, vo2 (hard).
Paces and power are NOT computed here; the athlete profile owns them.
"""
from __future__ import annotations

from typing import Any, Optional

ZONES = ("easy", "steady", "tempo", "threshold", "vo2")
PHASES = ("build", "peak", "easier", "mini_taper", "taper", "race_week", "recovery", "blocked", "base")
_ALL = PHASES
_TRAIN = ("build", "peak")

SLOT_KEYS = ("slot", "variants", "hard_day", "zone", "duration_min", "duration_max",
             "phases", "can_share_day", "never_before")

SLOTS: dict[str, dict[str, Any]] = {
    "easy": {"variants": ("recovery", "easy", "easy_strides"), "hard_day": False, "zone": "easy",
             "duration_range": (20, 75), "phases": _ALL, "can_share_day": True, "never_before": ()},
    "long": {"variants": ("long_easy", "long_progression", "long_race_pace"), "hard_day": True,
             "zone": "steady", "duration_range": (60, 165),
             "phases": ("build", "peak", "easier", "mini_taper"), "can_share_day": False,
             "never_before": ()},
    "threshold": {"variants": ("tempo", "threshold_reps"), "hard_day": True, "zone": "threshold",
                  "duration_range": (40, 80), "phases": ("build", "peak", "taper"),
                  "can_share_day": True, "never_before": ("long",)},
    "intervals": {"variants": ("vo2_reps", "hills"), "hard_day": True, "zone": "vo2",
                  "duration_range": (40, 75), "phases": ("build", "peak"),
                  "can_share_day": True, "never_before": ("long",)},
    "race_pace": {"variants": ("goal_pace_blocks", "taper_sharpener"), "hard_day": True,
                  "zone": "tempo", "duration_range": (40, 100),
                  "phases": ("build", "peak", "mini_taper", "taper"),
                  "can_share_day": False, "never_before": ("long",)},
    "strength": {"variants": ("A_lower", "B_upper_core", "light"), "hard_day": False,
                 "zone": None, "duration_range": (20, 60), "phases": _ALL[:6] + ("base",),
                 "can_share_day": True, "never_before": ("long", "intervals")},
    "plyo": {"variants": ("P1", "P2", "P3", "P4"), "hard_day": False, "zone": None,
             "duration_range": (15, 30), "phases": _TRAIN, "can_share_day": True,
             "never_before": ("threshold", "intervals", "race_pace", "race")},
    "race": {"variants": ("race",), "hard_day": True, "zone": None,
             "duration_range": (20, 300), "phases": _ALL, "can_share_day": False,
             "never_before": ()},
    "rest": {"variants": ("rest", "travel", "no_training"), "hard_day": False, "zone": None,
             "duration_range": (0, 0), "phases": _ALL, "can_share_day": False,
             "never_before": ()},
}
# The race-pace sharpener is the one light hard-day.
LIGHT_HARD_VARIANTS = ("taper_sharpener",)


def _step(sid, slot, variant, label, reps, work, recovery, zone, *, unit="min",
          warmup=15, cooldown=10, **extra):
    d = {"id": sid, "slot": slot, "variant": variant, "label": label, "reps": reps,
         "work": work, "work_unit": unit, "recovery": recovery, "zone": zone,
         "warmup_min": warmup, "cooldown_min": cooldown}
    d.update(extra)
    return d


# recovery is seconds of jog between reps (0 for a single continuous block)
LADDERS: dict[str, list[dict[str, Any]]] = {
    "threshold": [
        _step("T1", "threshold", "tempo", "20 min tempo", 1, 20, 0, "tempo"),
        _step("T2", "threshold", "tempo", "2×12 min", 2, 12, 120, "tempo"),
        _step("T3", "threshold", "tempo", "2×15 min", 2, 15, 120, "tempo"),
        _step("T4", "threshold", "threshold_reps", "5×6 min threshold", 5, 6, 90, "threshold"),
        _step("T5", "threshold", "threshold_reps", "4×8 min threshold", 4, 8, 120, "threshold"),
        _step("T6", "threshold", "threshold_reps", "3×10 min threshold", 3, 10, 150, "threshold"),
        _step("T7", "threshold", "threshold_reps", "2×20 min threshold", 2, 20, 180, "threshold"),
    ],
    "intervals": [
        _step("I1", "intervals", "hills", "8×60 s hills or 8×400 m", 8, 60, 90, "vo2", unit="s",
              alt_work=400, alt_unit="m"),
        _step("I2", "intervals", "vo2_reps", "6×800 m", 6, 800, 120, "vo2", unit="m"),
        _step("I3", "intervals", "vo2_reps", "5×1 km", 5, 1000, 150, "vo2", unit="m"),
        _step("I4", "intervals", "vo2_reps", "4×1.2 km", 4, 1200, 150, "vo2", unit="m"),
        _step("I5", "intervals", "vo2_reps", "5×1.2 km", 5, 1200, 150, "vo2", unit="m"),
        _step("I6", "intervals", "vo2_reps", "3×1.6 km", 3, 1600, 180, "vo2", unit="m"),
    ],
    "race_pace": [
        _step("R1", "race_pace", "goal_pace_blocks", "2×15 min marathon pace", 2, 15, 180, "tempo"),
        _step("R2", "race_pace", "goal_pace_blocks", "3×15 min marathon pace", 3, 15, 180, "tempo"),
        _step("R3", "race_pace", "goal_pace_blocks", "2×25 min marathon pace", 2, 25, 240, "tempo"),
        _step("R4", "race_pace", "goal_pace_blocks", "40 min continuous marathon pace", 1, 40, 0, "tempo"),
        _step("RS", "race_pace", "taper_sharpener", "Taper sharpener 4×1 km", 4, 1000, 120, "tempo",
              unit="m", warmup=12, cooldown=8),
    ],
    "plyo": [
        _step("P1", "plyo", "P1", "Pogo + ankle hops", 3, 20, 45, "easy", unit="reps",
              warmup=5, cooldown=0, exercises=("Pogo hops", "Ankle hops")),
        _step("P2", "plyo", "P2", "Skips + bounds", 3, 20, 60, "easy", unit="m",
              warmup=5, cooldown=0, exercises=("Skips", "Bounds")),
        _step("P3", "plyo", "P3", "Single-leg hops", 3, 8, 60, "easy", unit="reps",
              warmup=5, cooldown=0, exercises=("Single-leg hops",)),
        _step("P4", "plyo", "P4", "Drop jumps", 3, 6, 90, "easy", unit="reps",
              warmup=5, cooldown=0, exercises=("Drop jumps",),
              phases=("build", "peak"), never_taper=True, late_build_only=True),
    ],
}

# Long-run rules (spec "Long variants").
LONG_RULES = {
    "long_easy": {"max_growth_pct": 10, "cap_min": 150},
    "long_progression": {"steady_finish_min": (20, 30), "cap_min": 150},
    "long_race_pace": {"weeks_out": (6, 8), "blocks": ("R1", "R2", "R3"),
                       "longest_min": (150, 165), "longest_weeks_out": 3},
}

# Basic strength templates for a user with no tagged template (#2346). Prescribed sets × reps @ RPE, no weights.
# No fixed duration or TSS: minutes come from session_schema.strength_minutes, TSS from the RPE method.
# "side": "each" = one-sided, both sides count. Names must exist in the exercise library and pass
# session_builder.EQUIPMENT_EXCLUDE.
# Session RPE of the basic templates for the TSS estimate (the old fixed 30 / 25 / 18 TSS implied about 6).
BASIC_TEMPLATE_RPE = 6
FALLBACK_STRENGTH = {
    "A_lower": {"exercises": [
        {"name": "Back squat", "sets": 3, "reps": 5, "rpe": 8},
        {"name": "Romanian deadlift", "sets": 3, "reps": 6, "rpe": 7},
        {"name": "Split squat", "sets": 3, "reps": 8, "rpe": 7, "side": "each"},
        {"name": "Calf raise", "sets": 3, "reps": 12, "rpe": 7},
        {"name": "Plank", "sets": 3, "hold_s": 40}]},
    "B_upper_core": {"exercises": [
        {"name": "Dumbbell bench press", "sets": 3, "reps": 6, "rpe": 7},
        {"name": "One-arm dumbbell row", "sets": 3, "reps": 8, "rpe": 7, "side": "each"},
        {"name": "Dumbbell overhead press", "sets": 3, "reps": 8, "rpe": 7},
        {"name": "Dead bug", "sets": 3, "reps": 10},
        {"name": "Side plank", "sets": 2, "hold_s": 30, "side": "each"}]},
    "light": {"exercises": [
        {"name": "Split squat", "sets": 2, "reps": 6, "rpe": 6, "side": "each"},
        {"name": "Calf raise", "sets": 2, "reps": 12, "rpe": 6},
        {"name": "Glute bridge", "sets": 2, "reps": 10, "rpe": 6},
        {"name": "Plank", "sets": 2, "hold_s": 30}]},
}


def get_slot(slot: str) -> dict[str, Any]:
    """Rules for a slot, flat shape with duration_min / duration_max."""
    s = SLOTS[slot]
    lo, hi = s["duration_range"]
    return {"slot": slot, "variants": list(s["variants"]), "hard_day": s["hard_day"],
            "zone": s["zone"], "duration_min": lo, "duration_max": hi,
            "phases": list(s["phases"]), "can_share_day": s["can_share_day"],
            "never_before": list(s["never_before"])}


def is_hard_day(slot: str, variant: Optional[str] = None) -> bool:
    """Hard-day flag; the taper sharpener counts as a light (non-hard) day."""
    if variant in LIGHT_HARD_VARIANTS:
        return False
    return SLOTS[slot]["hard_day"]


def get_step(step_id: str) -> Optional[dict[str, Any]]:
    for steps in LADDERS.values():
        for st in steps:
            if st["id"] == step_id:
                return dict(st)
    return None


def ladder(slot: str) -> list[dict[str, Any]]:
    return [dict(s) for s in LADDERS.get(slot, [])]


def slot_allowed_in_phase(slot: str, phase: str) -> bool:
    return phase in SLOTS[slot]["phases"]


def can_precede(slot: str, next_slot: str) -> bool:
    """False when ``slot`` must never sit on the day before ``next_slot``."""
    return next_slot not in SLOTS[slot]["never_before"]


def max_long_minutes(recent_longest_min: float) -> float:
    """Long easy: recent longest + at most 10%, capped at 150 min."""
    cap = LONG_RULES["long_easy"]["cap_min"]
    return min(recent_longest_min * 1.10, max(cap, recent_longest_min))


def session_meta(slot: str, variant: Optional[str] = None, ladder_step: Optional[str] = None,
                 why: Optional[str] = None) -> dict[str, Any]:
    """The fields a drafted session stores in session_v2."""
    return {"slot": slot, "variant": variant, "ladder_step": ladder_step, "why": why}
