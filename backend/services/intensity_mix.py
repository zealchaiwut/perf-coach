"""S-4: intensity mix guardrail by phase (layer 1, pure, no DB).

Z1 / Z2 / Z3 share of run time, mapped onto the one band table (``lap_classify.BANDS``):
Z1 = easy + steady (< 90 % of threshold), Z2 = tempo + threshold (90-106 %), Z3 = hard (> 106 %).
Targets are guardrails of +-TOLERANCE points. See docs/revamp/specs/drafting-v2-spec.md
("Intensity mix by phase"). Nothing here is duplicated in JS.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Iterable, Optional

from backend.services import slot_catalog, week_slots
from backend.services.lap_classify import BAND_EASY, BAND_STEADY, BAND_TEMPO, BAND_THRESHOLD, zone_for

TOLERANCE = 5
EASY_STEP_MIN = 5
MIN_REPS = 2  # quality work is shortened down to this many reps, never below
POLARIZED_GOAL_KM = 10.5  # a 5k / 10k goal

TARGETS: dict[str, dict[str, int]] = {
    "early": {"z1": 85, "z2": 10, "z3": 5},
    "mid": {"z1": 80, "z2": 12, "z3": 8},
    "late": {"z1": 78, "z2": 17, "z3": 5},
    "peak": {"z1": 78, "z2": 17, "z3": 5},
    "taper": {"z1": 80, "z2": 12, "z3": 8},
    "deload": {"z1": 92, "z2": 6, "z3": 2},
    "base": {"z1": 92, "z2": 6, "z3": 2},  # V-2: base_targets.INTENSITY_TARGET
}
POLARIZED_PEAK = {"z1": 78, "z2": 7, "z3": 15}
_Z1_BANDS = {BAND_EASY, BAND_STEADY}
_Z2_BANDS = {BAND_TEMPO, BAND_THRESHOLD}


def phase_key(phase: Optional[str], stage: Optional[str] = None) -> str:
    if phase == "peak":
        return "peak"
    if phase in ("taper", "mini_taper", "race_week"):
        return "taper"
    if phase == "base":
        return "base"
    if phase in ("easier", "recovery", "blocked"):
        return "deload"
    return stage if stage in ("early", "mid", "late") else "mid"


def target_for(phase: Optional[str], stage: Optional[str] = None, goal_km: Optional[float] = None) -> dict[str, int]:
    key = phase_key(phase, stage)
    if key == "peak" and goal_km and 0 < float(goal_km) <= POLARIZED_GOAL_KM:
        return dict(POLARIZED_PEAK)
    return dict(TARGETS[key])


def zone_of_ratio(ratio: float) -> str:
    band = zone_for(ratio)
    return "z1" if band in _Z1_BANDS else ("z2" if band in _Z2_BANDS else "z3")


def run_zone_minutes(minutes: float, subtype: Optional[str], mix: Optional[list] = None) -> dict[str, float]:
    out = {"z1": 0.0, "z2": 0.0, "z3": 0.0}
    for m, ratio in week_slots._segments(float(minutes or 0), subtype or "easy", mix):
        out[zone_of_ratio(ratio)] += m
    return out


def zone_minutes(runs: Iterable[tuple[float, Optional[str], Optional[list]]]) -> dict[str, float]:
    tot = {"z1": 0.0, "z2": 0.0, "z3": 0.0}
    for minutes, subtype, mix in runs:
        for k, v in run_zone_minutes(minutes, subtype, mix).items():
            tot[k] += v
    return tot


def _pcts(zm: dict[str, float]) -> Optional[dict[str, int]]:
    total = sum(zm.values())
    if total <= 0:
        return None
    z1, z2 = int(round(100 * zm["z1"] / total)), int(round(100 * zm["z2"] / total))
    return {"z1": z1, "z2": z2, "z3": max(0, 100 - z1 - z2)}


def over_target(zm: dict[str, float], target: dict[str, int]) -> bool:
    p = _pcts(zm)
    return bool(p) and any(p[k] > target[k] + TOLERANCE for k in ("z2", "z3"))


def intensity_payload(runs: Iterable[tuple[float, Optional[str], Optional[list]]], target: dict[str, int]) -> dict[str, Any]:
    """{z1, z2, z3, target, ok}: whole-percent shares of run time and whether each is within the tolerance."""
    p = _pcts(zone_minutes(runs))
    if p is None:
        return {"z1": 0, "z2": 0, "z3": 0, "target": dict(target), "ok": None}
    return {**p, "target": dict(target), "ok": all(abs(p[k] - target[k]) <= TOLERANCE for k in ("z1", "z2", "z3"))}


def _runs_of(specs: list[dict]) -> list[tuple[float, Optional[str], Optional[list]]]:
    out = []
    for s in specs:
        st = s.get("structure") or {}
        if s["session_type"] != "run" or st.get("race") or not st.get("duration_minutes"):
            continue
        out.append((float(st["duration_minutes"]), st.get("run_subtype"), st.get("intensity_mix")))
    return out


def adjust_week(specs: list[dict], target: dict[str, int], pace: Optional[float] = None,
                budget: Optional[float] = None) -> list[str]:
    """After sizing: if Z2 or Z3 is over target + tolerance, shorten quality reps (never under MIN_REPS or
    a continuous block), then lengthen easy runs to bring the band back. Returns the week notes.
    With ``budget``, an adjustment that would leave the week's TSS under 90 % of it is rolled back."""
    if not over_target(zone_minutes(_runs_of(specs)), target):
        return []
    snapshot = copy.deepcopy(specs)
    notes: list[str] = []
    easy_room = [s for s in specs if s["session_type"] == "run" and (s["structure"] or {}).get("run_subtype") == "easy"
                 and 0 < int((s["structure"] or {}).get("duration_minutes") or 0) + EASY_STEP_MIN <= week_slots.EASY_MAX_MIN]
    if not easy_room:
        return []  # nothing to lengthen: shortening quality alone would only drain the week's TSS
    quality = [s for s in specs if s["session_type"] == "run" and (s["structure"] or {}).get("ladder_step")
               and (s["structure"] or {}).get("slot") in ("threshold", "intervals", "race_pace")]
    quality.sort(key=lambda s: -float((s["structure"] or {}).get("target_tss") or 0))
    shortened = False
    for q in quality:
        st = q["structure"]
        step = slot_catalog.get_step(st["ladder_step"])
        if not step:
            continue
        reps = int(st.get("reps") or step["reps"])
        while reps > MIN_REPS and over_target(zone_minutes(_runs_of(specs)), target):
            reps -= 1
            minutes, mix = week_slots.ladder_minutes({**step, "reps": reps}, pace)
            st["reps"] = reps
            st["duration_minutes"] = int(round(minutes))
            st["intensity_mix"] = [list(x) for x in mix]
            q["name"] = re.sub(r"\d+( ×)", lambda m: f"{reps}{m.group(1)}", q["name"], count=1)
            q["estimated_tss"] = st["target_tss"] = round(week_slots.run_tss(minutes, "easy", mix, pace), 1)
            shortened = True
    if shortened:
        notes.append(f"Quality shortened to hold the {target['z1']} / {target['z2']} / {target['z3']} intensity mix")
    easy = [s for s in specs if s["session_type"] == "run" and (s["structure"] or {}).get("run_subtype") == "easy"
            and (s["structure"] or {}).get("duration_minutes")]
    lengthened = False
    while over_target(zone_minutes(_runs_of(specs)), target):
        grew = False
        for s in easy:
            m = int(s["structure"]["duration_minutes"])
            if m + EASY_STEP_MIN > week_slots.EASY_MAX_MIN:
                continue
            m += EASY_STEP_MIN
            s["structure"]["duration_minutes"] = m
            s["estimated_tss"] = s["structure"]["target_tss"] = week_slots.run_tss(m, "easy", pace=pace)
            s["name"] = f"Easy {m} min" + (" + strides" if "strides" in (s["name"] or "") else "")
            grew = lengthened = True
            if not over_target(zone_minutes(_runs_of(specs)), target):
                break
        if not grew:
            break
    if lengthened:
        notes.append("Easy runs lengthened to keep the intensity mix in band")
    if over_target(zone_minutes(_runs_of(specs)), target):
        notes.append("Intensity mix still above target · quality is at its ladder minimum and easy runs at their cap")
    if budget and sum(float(x.get("estimated_tss") or 0) for x in specs
                      if not (x["structure"] or {}).get("race")) < 0.9 * budget:
        for x, old in zip(specs, snapshot):  # would leave the week under its TSS band: keep the sized week
            x.clear()
            x.update(old)
        return []
    return notes
