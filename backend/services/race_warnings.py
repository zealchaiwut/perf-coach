"""BB-4 race warning rules: the one owner (add-race form, races card and readiness all read this).

Pure rules over plain race dicts; ``load_races`` reads a user's races. Warnings never block a save.
Week numbers are per user (Plan settings > Advanced) with the defaults below. See
docs/revamp/specs/readiness-spec.md.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

MARATHON_MIN_KM = 41.0
HALF_MIN_KM, HALF_MAX_KM = 20.0, 22.5
LONG_RACE_SECONDS = 4 * 3600
HARD_RPE = 7
EASY_RPE = 6

# Plan settings keys (per user) -> default. Merged into v3_load_plan.V3_PLAN_DEFAULTS.
WARN_DEFAULTS: dict[str, int] = {
    "warn_marathon_weeks": 8,   # marathon / over 4 h, before an A race: red
    "warn_a_weeks": 4,          # another A race before an A race: red
    "warn_half_weeks": 3,       # hard half marathon before any race: amber
    "warn_many_weeks": 8,       # window for the count below: amber
    "warn_many_count": 3,       # races inside that window: amber
    "warn_easy_c_days": 7,      # a C race at RPE 6 or lower, further back than this, raises no warning by itself
}


def warn_cfg(settings: Optional[dict[str, Any]]) -> dict[str, int]:
    out = dict(WARN_DEFAULTS)
    for k in out:
        v = (settings or {}).get(k)
        if v is not None:
            try:
                out[k] = int(v)
            except (TypeError, ValueError):
                pass
    return out


def _d(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def _km(r) -> Optional[float]:
    v = r.get("distance_km")
    return float(v) if v is not None else None


def is_marathon(r) -> bool:
    km = _km(r)
    return km is not None and km >= MARATHON_MIN_KM


def is_half(r) -> bool:
    km = _km(r)
    return km is not None and HALF_MIN_KM <= km <= HALF_MAX_KM


def is_long_race(r) -> bool:
    """A marathon, or any race that takes over 4 hours (actual time, else goal time)."""
    sec = r.get("actual_time_seconds") or r.get("goal_time_seconds")
    return is_marathon(r) or bool(sec and int(sec) > LONG_RACE_SECONDS)


def is_easy_c(r) -> bool:
    rpe = r.get("planned_rpe")
    return str(r.get("priority") or "A").upper() == "C" and rpe is not None and int(rpe) <= EASY_RPE


def is_hard(r) -> bool:
    rpe = r.get("planned_rpe")
    return str(r.get("priority") or "A").upper() in ("A", "B") or (rpe is not None and int(rpe) >= HARD_RPE)


def _label(r) -> str:
    return str(r.get("name") or "another race")


def _pair_warnings(e: dict, l: dict, cfg: dict[str, int]) -> list[dict[str, Any]]:
    """Rules for one earlier race ``e`` before a later race ``l``. Both directions use this one function."""
    gap = (_d(l["race_date"]) - _d(e["race_date"])).days
    if gap <= 0:
        return []
    out = []
    quiet = is_easy_c(e) and gap > cfg["warn_easy_c_days"]
    l_pri = str(l.get("priority") or "A").upper()
    e_pri = str(e.get("priority") or "A").upper()
    if not quiet and l_pri == "A" and is_long_race(e) and gap <= cfg["warn_marathon_weeks"] * 7:
        out.append({"rule": "marathon_before_a", "level": "red", "days": gap,
                    "text": f"{_label(e)} is {gap} days before {_label(l)}, an A race. A marathon needs up to {cfg['warn_marathon_weeks']} weeks to recover from."})
    if not quiet and l_pri == "A" and e_pri == "A" and gap <= cfg["warn_a_weeks"] * 7:
        out.append({"rule": "a_before_a", "level": "red", "days": gap,
                    "text": f"{_label(e)}, an A race, is only {gap} days before {_label(l)}, another A race."})
    if not quiet and is_half(e) and is_hard(e) and gap <= cfg["warn_half_weeks"] * 7:
        out.append({"rule": "hard_half_before", "level": "amber", "days": gap,
                    "text": f"{_label(e)} is a half marathon raced hard, {gap} days before {_label(l)}."})
    for w in out:
        w["earlier_id"] = e.get("id")
        w["later_id"] = l.get("id")
    return out


def _count_warning(l: dict, others: list[dict], cfg: dict[str, int]) -> Optional[dict[str, Any]]:
    ld = _d(l["race_date"])
    before = [r for r in others if 0 < (ld - _d(r["race_date"])).days <= cfg["warn_many_weeks"] * 7]
    if len(before) >= cfg["warn_many_count"]:
        return {"rule": "many_races", "level": "amber", "count": len(before), "later_id": l.get("id"),
                "text": f"{len(before)} races in the {cfg['warn_many_weeks']} weeks before {_label(l)}."}
    return None


def warnings_for(race: dict, races: list[dict], settings: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """All warnings that involve ``race`` (as the earlier or the later race). ``races`` may include it or not."""
    cfg = warn_cfg(settings)
    others = [r for r in races if r.get("id") is None or r.get("id") != race.get("id")]
    out: list[dict[str, Any]] = []
    for o in others:
        od, rd = _d(o["race_date"]), _d(race["race_date"])
        if od < rd:
            out += _pair_warnings(o, race, cfg)
        elif od > rd:
            out += _pair_warnings(race, o, cfg)
    cw = _count_warning(race, others, cfg)
    if cw:
        out.append(cw)
    # A new race can also tip a later race into the count rule (both directions).
    for o in others:
        if _d(o["race_date"]) > _d(race["race_date"]):
            rest = [x for x in others if x is not o]
            w = _count_warning(o, rest + [race], cfg)
            if w and not _count_warning(o, rest, cfg):
                out.append({**w, "text": w["text"] + " This race would be one of them."})
    return sorted(out, key=lambda w: (w["level"] != "red", w.get("days") or 0))


def worst_level(warns: list[dict]) -> Optional[str]:
    if any(w["level"] == "red" for w in warns):
        return "red"
    return "amber" if warns else None


def all_warnings(races: list[dict], settings: Optional[dict[str, Any]] = None) -> dict[str, list[dict]]:
    """race id -> warnings, for every race in the list (the races card)."""
    return {r["id"]: warnings_for(r, races, settings) for r in races if r.get("id")}


def race_dict(r) -> dict[str, Any]:
    return {"id": str(r.id), "name": r.name, "race_date": r.race_date,
            "distance_km": float(r.distance_km) if r.distance_km is not None else None,
            "priority": r.priority, "planned_rpe": r.planned_rpe, "goal_time_seconds": r.goal_time_seconds,
            "actual_time_seconds": r.actual_time_seconds, "status": r.status}


def load_races(session, user_id) -> list[dict[str, Any]]:
    """The user's real races (not checkpoints, not abandoned) as plain dicts."""
    from backend.models import Race

    q = session.query(Race).filter(Race.user_id == user_id, Race.status != "abandoned", Race.race_type == "race")
    return [race_dict(r) for r in q.order_by(Race.race_date).all()]
