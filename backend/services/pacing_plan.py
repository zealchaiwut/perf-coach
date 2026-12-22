"""Race pacing plan owner (W-1): validation, suggestion, and the one-line label.

Stored per race as ``races.pacing_plan`` (JSON): ``cap_km``, ``cap_type`` (hr|power|pace),
``cap_value``, ``then_target`` (pace s/km or power W, same unit family as the goal),
``notes``. Suggestions come from the athlete profile (zones/thresholds) and the race goal;
every value reports the rule that produced it. No LLM, no JS maths.
"""
from __future__ import annotations

from typing import Any, Optional

DEFAULT_CAP_KM = 5.0
CAP_TYPES = ("hr", "power", "pace")
PACE_BUFFER_SEC = 7          # midpoint of the 5-10 s/km rule
PACE_BUFFER_RANGE = (5, 10)
POWER_DISCOUNT = 0.03
# (min race km, share of threshold HR) — longest race first; share of max HR as fallback.
_HR_BY_DISTANCE = ((35.0, 0.90, 0.80), (18.0, 0.95, 0.85), (8.0, 1.00, 0.90), (0.0, 1.03, 0.93))


def _fmt_pace(sec: Optional[int]) -> str:
    if not sec:
        return ""
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def validate(plan: Any) -> Optional[dict]:
    """Normalise a client plan. ``None``/empty clears. Raises ValueError(field, msg)."""
    if plan in (None, {}):
        return None
    if not isinstance(plan, dict):
        raise ValueError(("pacing_plan", "must be an object"))
    cap_type = plan.get("cap_type")
    if cap_type not in CAP_TYPES:
        raise ValueError(("pacing_plan.cap_type", "must be one of hr, power, pace"))
    try:
        cap_km = float(plan.get("cap_km", DEFAULT_CAP_KM))
        cap_value = int(round(float(plan["cap_value"])))
    except (KeyError, TypeError, ValueError):
        raise ValueError(("pacing_plan.cap_value", "cap_value and cap_km must be numbers"))
    if not 0 < cap_km <= 100:
        raise ValueError(("pacing_plan.cap_km", "must be between 0 and 100"))
    if cap_value <= 0:
        raise ValueError(("pacing_plan.cap_value", "must be positive"))
    then = plan.get("then_target")
    if then is not None:
        try:
            then = int(round(float(then)))
        except (TypeError, ValueError):
            raise ValueError(("pacing_plan.then_target", "must be a number"))
        if then <= 0:
            raise ValueError(("pacing_plan.then_target", "must be positive"))
    notes = (plan.get("notes") or "").strip() or None
    return {"cap_km": cap_km, "cap_type": cap_type, "cap_value": cap_value,
            "then_target": then, "notes": notes}


def suggest(profile: dict, race) -> dict[str, Any]:
    """Suggested plans for each cap type the athlete's data supports, with the rule used."""
    km = float(race.distance_km) if race.distance_km else None
    goal_pace = None
    if race.goal_time_seconds and km:
        goal_pace = round(race.goal_time_seconds / km)
    th = profile.get("thresholds") or {}
    out: dict[str, Any] = {"cap_km": DEFAULT_CAP_KM, "options": {}, "default_cap_type": None}

    if goal_pace:
        out["options"]["pace"] = {
            "cap_type": "pace", "cap_value": goal_pace + PACE_BUFFER_SEC, "then_target": goal_pace,
            "rule": f"Goal pace {_fmt_pace(goal_pace)}/km + {PACE_BUFFER_RANGE[0]}–{PACE_BUFFER_RANGE[1]} s/km "
                    f"(+{PACE_BUFFER_SEC}) for the first {DEFAULT_CAP_KM:g} km",
        }
    lthr = (th.get("threshold_hr") or {}).get("value")
    max_hr = (th.get("max_hr") or {}).get("value")
    if km and (lthr or max_hr):
        for min_km, lt_share, max_share in _HR_BY_DISTANCE:
            if km >= min_km:
                break
        if lthr:
            hr, rule = round(lthr * lt_share), f"{round(lt_share * 100)}% of threshold HR {lthr} for a {km:g} km race"
        else:
            hr, rule = round(max_hr * max_share), f"{round(max_share * 100)}% of max HR {max_hr} for a {km:g} km race"
        out["options"]["hr"] = {"cap_type": "hr", "cap_value": hr, "then_target": goal_pace, "rule": rule}
    cp = (th.get("cp") or {}).get("value")
    tpace = (th.get("threshold_pace") or {}).get("value")
    if goal_pace and cp and tpace:
        goal_w = round(cp * tpace / goal_pace)
        out["options"]["power"] = {
            "cap_type": "power", "cap_value": round(goal_w * (1 - POWER_DISCOUNT)), "then_target": goal_w,
            "rule": f"Goal power ≈ {goal_w} W (CP {cp} W × threshold pace / goal pace) − 3%",
        }
    for t in ("hr", "pace", "power"):
        if t in out["options"]:
            out["default_cap_type"] = t
            break
    return out


def label(plan: Optional[dict]) -> Optional[str]:
    """'First 5 km: HR ≤ 155 · then 6:20/km' — the race-morning line."""
    if not plan:
        return None
    t, v, k = plan.get("cap_type"), plan.get("cap_value"), plan.get("cap_km") or DEFAULT_CAP_KM
    cap = {"hr": f"HR ≤ {v}", "power": f"≤ {v} W", "pace": f"≥ {_fmt_pace(v)}/km"}.get(t)
    if cap is None:
        return None
    s = f"First {k:g} km: {cap}"
    then = plan.get("then_target")
    if then:
        s += f" · then {then} W" if t == "power" else f" · then {_fmt_pace(then)}/km"
    return s

