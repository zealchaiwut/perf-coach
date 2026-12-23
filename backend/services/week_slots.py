"""S-3: slot sizing for a drafted week (layer 1, pure, no DB).

Decides, from the week's training TSS, how many runs and how many quality
sessions the week gets, which quality pair the phase asks for, and each slot's
TSS budget and minutes. Slot types, variants and ladders come from
``slot_catalog``; zone ratios from ``lap_classify.BANDS``; run TSS and km from
``running_tss_pace.calculate_running_tss_pace`` (one owner). Nothing here is
duplicated in JS.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from backend.services import slot_catalog
from backend.services.lap_classify import BANDS
from backend.services.running_tss_pace import tss_for_segments

DEFAULT_THRESHOLD_PACE = 360  # s/km, only when the athlete profile has none
QUALITY_TWO_TSS = 250  # from about this training TSS, build / peak weeks get two quality sessions
QUALITY_SHARE = 0.225  # quality budget: 20-25 % of the week's TSS
QUALITY_SPLIT = 0.55  # main session's share of the quality budget; the second gets the rest
LONG_SHARE_TARGET = 0.275  # long run: 25-30 % of the week's TSS
RUN_TSS_PER_SESSION = 70  # run TSS one run absorbs; sizes the run count
KM_TOLERANCE = 0.10
EASY_MIN_MIN, EASY_MAX_MIN = 25, 60
LONG_MIN_MIN, LONG_MAX_MIN = 60, 150
STRIDES_MIN = 8  # minutes of strides inside an "easy + strides" run
_EASY_RATIO = 0.70

# stage -> ordered (slot, ladder step ids) pair; the first is the main quality session
PAIR_BY_STAGE: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "early": [("threshold", ("T1", "T2", "T3")), ("intervals", ("I1", "I2"))],
    "mid": [("intervals", ("I2", "I3", "I4", "I5")), ("threshold", ("T4", "T5", "T6"))],
    "late": [("threshold", ("T4", "T5", "T6", "T7")), ("race_pace", ("R1", "R2", "R3", "R4"))],
    "taper": [("race_pace", ("RS",))],
}
SLOT_TITLE = {"threshold": "Threshold", "intervals": "Intervals", "race_pace": "Race pace"}
_SUBTYPE = {"tempo": "tempo", "threshold_reps": "threshold", "vo2_reps": "interval", "hills": "interval",
            "goal_pace_blocks": "tempo", "taper_sharpener": "tempo"}


def band_ratio(band: str) -> float:
    """Mid-band intensity ratio (threshold pace / pace) from the one band table."""
    if band == "vo2":
        band = "hard"
    if band == "easy":
        return _EASY_RATIO
    for name, lo, hi in BANDS:
        if name == band:
            return (lo + hi) / 2.0 if hi else lo + 0.04
    return _EASY_RATIO


MIX_BY_SUBTYPE: dict[str, list[tuple[float, float]]] = {
    "easy": [(1.0, _EASY_RATIO)],
    "longrun": [(0.85, _EASY_RATIO), (0.15, band_ratio("steady"))],
    "interval": [(0.40, _EASY_RATIO), (0.35, band_ratio("vo2")), (0.25, _EASY_RATIO)],
    "tempo": [(0.40, _EASY_RATIO), (0.45, band_ratio("tempo")), (0.15, _EASY_RATIO)],
    "threshold": [(0.40, _EASY_RATIO), (0.45, band_ratio("threshold")), (0.15, _EASY_RATIO)],
}


def _segments(minutes: float, subtype: str, mix: Optional[list]) -> list[tuple[float, float]]:
    m = [tuple(x) for x in (mix or MIX_BY_SUBTYPE.get(subtype) or MIX_BY_SUBTYPE["easy"])]
    return [(minutes * f, r) for f, r in m]


def run_tss(minutes: float, subtype: str, mix: Optional[list] = None, pace: Optional[float] = None) -> float:
    """TSS of a run: its minutes and intensity mix through calculate_running_tss_pace."""
    return tss_for_segments(pace or DEFAULT_THRESHOLD_PACE, _segments(minutes, subtype, mix))["tss"]


def run_km(minutes: float, subtype: str, mix: Optional[list] = None, pace: Optional[float] = None) -> float:
    return tss_for_segments(pace or DEFAULT_THRESHOLD_PACE, _segments(minutes, subtype, mix))["km"]


def minutes_for_tss(tss: float, subtype: str, lo: float, hi: float, mix: Optional[list] = None,
                    pace: Optional[float] = None) -> int:
    """Whole minutes (clamped to lo..hi) whose TSS is closest to ``tss``; TSS is linear in minutes."""
    per_min = run_tss(60.0, subtype, mix, pace) / 60.0
    if per_min <= 0:
        return int(lo)
    return int(max(lo, min(hi, round(tss / per_min))))


def quality_count(phase: str, training_tss: float) -> int:
    """1 under QUALITY_TWO_TSS or in deload / taper weeks; 2 from it in build / peak."""
    if phase in ("build", "peak"):
        return 2 if training_tss >= QUALITY_TWO_TSS else 1
    if phase in ("taper", "mini_taper"):
        return 1
    return 0


def run_count(training_tss: float, fixed_tss: float, min_run_days: int, max_runs: int) -> int:
    """Runs in the week: enough to carry the run TSS, never under min_run_days, never over the open days."""
    need = math.ceil(max(0.0, training_tss - fixed_tss) / RUN_TSS_PER_SESSION)
    return max(0, min(max(need, int(min_run_days or 0)), max_runs))


def stage_for(phase: str, stage: Optional[str]) -> str:
    if phase in ("taper", "mini_taper"):
        return "taper"
    if phase == "peak":
        return "late"
    return stage if stage in ("early", "mid", "late") else "mid"


def quality_pair(phase: str, stage: Optional[str], count: int,
                 quality_types: Optional[list] = None) -> list[tuple[str, tuple[str, ...]]]:
    """The first ``count`` (slot, allowed ladder steps) of the phase pair; ``quality_types`` overrides."""
    st = stage_for(phase, stage)
    pair = list(PAIR_BY_STAGE[st])
    if quality_types and st != "taper":
        by_slot = {s: steps for p in PAIR_BY_STAGE.values() for s, steps in p}
        chosen = [(q, tuple(x["id"] for x in slot_catalog.ladder(q))) for q in quality_types
                  if q in by_slot and q in slot_catalog.LADDERS]
        if chosen:
            pair = chosen
    return pair[:count]


def with_priority(pair: list[tuple[str, tuple[str, ...]]], count: int, slot: str, step: str
                  ) -> list[tuple[str, tuple[str, ...]]]:
    """#2334: the priority session takes the first quality place, at its own step, before the phase's normal
    choice. The phase pair's entry for the same slot is dropped; the rest moves down (threshold becomes second
    when race pace takes first). Cut to ``count`` places."""
    return ([(slot, (step,))] + [p for p in pair if p[0] != slot])[:max(0, count)]


def ladder_minutes(step: dict, pace: Optional[float] = None) -> tuple[float, list[tuple[float, float]]]:
    """(total minutes, [(fraction, ratio)] mix) of one ladder step at the zone's intensity."""
    pace = pace or DEFAULT_THRESHOLD_PACE
    ratio = band_ratio(step["zone"])
    reps, work = int(step["reps"]), float(step["work"])
    unit = step.get("work_unit") or "min"
    if unit == "min":
        work_min = work
    elif unit == "s":
        work_min = work / 60.0
    else:  # metres at the zone's pace
        work_min = work / 1000.0 * (pace / ratio) / 60.0
    rec_min = max(0, reps - 1) * float(step.get("recovery") or 0) / 60.0
    easy_min = float(step.get("warmup_min", 15)) + float(step.get("cooldown_min", 10)) + rec_min
    work_total = reps * work_min
    total = easy_min + work_total
    return total, [(easy_min / total, _EASY_RATIO), (work_total / total, ratio)]


LADDER_TSS_LO, LADDER_TSS_SPAN = 200.0, 250.0  # week TSS 200 -> lowest allowed rung, 450 -> highest


def pick_step(slot: str, allowed: tuple[str, ...], training_tss: float, pace: Optional[float] = None) -> dict:
    """The rung for this week's size: a bigger week sits higher on the slot's allowed rungs.

    Position = (training TSS - LADDER_TSS_LO) / LADDER_TSS_SPAN over the allowed rungs, easiest first.
    The session's TSS then comes from the rung's own minutes and zone (#2216), never scaled to a budget;
    the long run and easy runs absorb what is left of the week.
    """
    steps = [st for st in slot_catalog.ladder(slot) if st["id"] in allowed]
    pos = max(0.0, min(1.0, (training_tss - LADDER_TSS_LO) / LADDER_TSS_SPAN))
    step = steps[int(round(pos * (len(steps) - 1)))]
    minutes, mix = ladder_minutes(step, pace)
    return {"step": step, "minutes": int(round(minutes)), "mix": mix, "tss": run_tss(minutes, "easy", mix, pace)}


def work_label(step: dict) -> str:
    unit = step.get("work_unit") or "min"
    work = step["work"]
    if unit == "m":
        return f"{work / 1000:g} km" if work >= 1000 and work % 100 == 0 and work != 800 else f"{int(work)} m"
    if unit == "s":
        return f"{int(work)} s"
    return f"{int(work)} min"


def quality_spec(slot: str, allowed: tuple[str, ...], training_tss: float, pace: Optional[float] = None) -> dict[str, Any]:
    """Sized quality slot: name, subtype, minutes, TSS, intensity mix and the slot_catalog meta."""
    pick = pick_step(slot, allowed, training_tss, pace)
    step = pick["step"]
    variant = step["variant"]
    wl = work_label(step)
    reps = int(step["reps"])
    if slot == "threshold":
        label = f"{reps} × {wl}" if reps > 1 else wl
        name = f"Threshold {label}" + (" tempo" if variant == "tempo" else "")
    elif slot == "intervals":
        name = f"Intervals {reps} × {wl}"
    elif variant == "taper_sharpener":
        name = f"Short sharpener {reps} × {wl}"
    else:
        name = f"Race pace {reps} × {wl}" if reps > 1 else f"Race pace {wl}"
    return {
        "name": name, "subtype": _SUBTYPE[variant], "minutes": pick["minutes"], "tss": pick["tss"],
        "mix": pick["mix"], "reps": reps, "work_label": wl, "slot": slot, "variant": variant,
        "ladder_step": step["id"],
        "why": f"{SLOT_TITLE[slot]} {step['label']} sized to this week's quality budget",
        "meta": slot_catalog.session_meta(slot, variant, step["id"]),
    }


def split_budget(training_tss: float, n_quality: int, has_long: bool, quality_tss: float,
                 strength_tss: float, plyo_tss: float) -> dict:
    """Per-slot TSS budget: long 25-30 %, quality 20-25 % (55 / 45), fixed work at template cost, easy the rest."""
    long_b = LONG_SHARE_TARGET * training_tss if has_long else 0.0
    q_total = QUALITY_SHARE * training_tss if n_quality else 0.0
    main = q_total * (QUALITY_SPLIT if n_quality > 1 else 1.0)
    second = q_total - main if n_quality > 1 else 0.0
    easy = max(0.0, training_tss - long_b - quality_tss - strength_tss - plyo_tss)
    return {"long": long_b, "quality_main": main, "quality_second": second, "easy": easy}


def km_check(runs_km: float, planned_km: Optional[float]) -> Optional[float]:
    """Factor to scale easy minutes by when drafted km is outside ±10 % of planned_km, else None."""
    if not planned_km or planned_km <= 0 or runs_km <= 0:
        return None
    if abs(runs_km - planned_km) <= KM_TOLERANCE * planned_km:
        return None
    return planned_km / runs_km
