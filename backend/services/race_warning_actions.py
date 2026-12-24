"""BB-6 (#2359): the backend side of the readiness and warning cards on Season and Home.

One owner for: the readiness window, the easier goal and recovery offer, the Races-nearby card (Set all, Undo,
Dismiss) and the post-race temperature ask. No maths in JS. Rules: docs/revamp/specs/readiness-spec.md.
"""
from __future__ import annotations

import math
import uuid
from datetime import date
from typing import Any, Optional

from backend.services import race_warnings as rw

WINDOW_WEEKS = {"A": 10, "B": 4, "C": 1}   # readiness shows this many weeks before the race
EASIER_GOAL_PCT = 0.05                      # the easier goal is 5 percent slower, rounded up to a whole minute
RECOVERY_OFFER_DAYS = 14                    # "2 easier weeks" after the marathon, as recovery days
EASY_RPE = 6
_UI = "_ui"


def window_weeks(priority: Optional[str]) -> int:
    return WINDOW_WEEKS.get(str(priority or "A").upper(), WINDOW_WEEKS["A"])


def readiness_window(race: dict, today: date) -> dict[str, Any]:
    """Whether the readiness row shows for this race today (upcoming only)."""
    days = (rw._d(race["race_date"]) - today).days
    weeks = window_weeks(race.get("priority"))
    show = race.get("status", "planned") == "planned" and 0 <= days <= weeks * 7
    return {"weeks": weeks, "days_to_race": days, "show": show}


def easier_goal_seconds(goal_seconds: Optional[int]) -> Optional[int]:
    if not goal_seconds:
        return None
    return int(math.ceil(goal_seconds * (1 + EASIER_GOAL_PCT) / 60.0) * 60)


def choices_for(race: dict, warnings: list[dict], races: list[dict]) -> Optional[dict[str, Any]]:
    """The three answers to a warning on an A race. None when there is nothing to answer."""
    if not warnings:
        return None
    by_id = {r.get("id"): r for r in races if r.get("id")}
    # The earlier long race that causes a red warning gets the recovery offer.
    marathon = next((by_id.get(w.get("earlier_id")) for w in warnings if w["rule"] == "marathon_before_a" and by_id.get(w.get("earlier_id"))), None)
    offer = None
    if marathon is not None:
        offer = {"race_id": marathon["id"], "race_name": marathon["name"], "recovery_days": RECOVERY_OFFER_DAYS,
                 "text": f"2 easier weeks after {marathon['name']} as recovery days."}
    return {
        "make_b": {"label": "Make it a B race", "priority": "B", "text": "Train through it. No time goal from your best shape."},
        "easier": {"label": "Keep A, with an easier goal", "priority": "A", "goal_time_seconds": easier_goal_seconds(race.get("goal_time_seconds")),
                   "recovery_offer": offer, "text": "A slower goal that fits the shorter recovery."},
        "keep": {"label": "Keep A as it is", "priority": "A", "text": "The warning stays on the race."},
    }


def timeline(race: dict, warnings: list[dict], races: list[dict]) -> list[dict[str, Any]]:
    """The two (or more) races of the warning in date order, with days between, for the timeline on board 24c."""
    ids = {race.get("id")}
    for w in warnings:
        ids.update(i for i in (w.get("earlier_id"), w.get("later_id")) if i)
    items = [r for r in races if r.get("id") in ids and r.get("id") != race.get("id")] + [race]
    items.sort(key=lambda r: rw._d(r["race_date"]))
    out, prev = [], None
    for r in items:
        d = rw._d(r["race_date"])
        out.append({"id": r.get("id"), "name": r.get("name") or "This race", "date": d.isoformat(), "priority": r.get("priority"),
                    "distance_km": r.get("distance_km"), "days_after_previous": (d - prev).days if prev else None})
        prev = d
    return out


# ── Races nearby (existing A race) ───────────────────────────────────────────

def _ui(row) -> dict:
    phase = row.phase if row is not None and isinstance(row.phase, dict) else {}
    return dict(phase.get(_UI) or {}) if isinstance(phase.get(_UI), dict) else {}


def _write_ui(session, user_id, patch: dict[str, Any]) -> None:
    from backend.models import RevampLoadSettings

    row = session.get(RevampLoadSettings, user_id)
    if row is None:
        row = RevampLoadSettings(user_id=user_id, phase={})
        session.add(row)
    phase = dict(row.phase or {}) if isinstance(row.phase, dict) else {}
    ui = _ui(row)
    ui.update(patch)
    phase[_UI] = ui
    row.phase = phase
    session.flush()


def nearby_races(race: dict, races: list[dict], settings: Optional[dict] = None) -> list[dict]:
    cfg = rw.warn_cfg(settings)
    rd = rw._d(race["race_date"])
    out = [r for r in races if r.get("id") != race.get("id") and 0 < (rd - rw._d(r["race_date"])).days <= cfg["warn_many_weeks"] * 7]
    return sorted(out, key=lambda r: rw._d(r["race_date"]))


def signature(race: dict, near: list[dict]) -> str:
    """Changes whenever the A race or any race near it changes (date, priority, effort, distance)."""
    bits = [f"{race.get('id')}:{rw._d(race['race_date'])}"] + [
        f"{r['id']}:{rw._d(r['race_date'])}:{r.get('priority')}:{r.get('planned_rpe')}:{r.get('distance_km')}:{r.get('status')}" for r in near]
    return "|".join(bits)


def nearby_card(session, user_id, race_obj, settings: Optional[dict] = None) -> Optional[dict[str, Any]]:
    """The Races nearby card for an A race. None when it is not an A race, has no count warning, or was dismissed."""
    from backend.models import RevampLoadSettings

    race = rw.race_dict(race_obj)
    if str(race["priority"]).upper() != "A" or race["status"] != "planned":
        return None
    races = rw.load_races(session, user_id)
    cfg = rw.warn_cfg(settings)
    near = nearby_races(race, races, settings)
    warns = rw.warnings_for(race, races, settings)
    if not any(w["rule"] == "many_races" and w.get("later_id") == race["id"] for w in warns):
        return None
    row = session.get(RevampLoadSettings, user_id)
    ui = _ui(row)
    sig = signature(race, near)
    if (ui.get("nearby_dismissed") or {}).get(race["id"]) == sig:
        return None
    rd = rw._d(race["race_date"])
    undo = (ui.get("nearby_undo") or {}).get(race["id"])
    changeable = [r for r in near if str(r["priority"]).upper() == "C" and r["status"] == "planned" and (r.get("planned_rpe") or 0) > EASY_RPE]
    return {"race_id": race["id"], "race_name": race["name"], "count": len(near), "weeks": cfg["warn_many_weeks"],
            "races": [{"id": r["id"], "name": r["name"], "date": rw._d(r["race_date"]).isoformat(), "days_before": (rd - rw._d(r["race_date"])).days,
                       "priority": r["priority"], "planned_rpe": r.get("planned_rpe"), "distance_km": r.get("distance_km")} for r in near],
            "text": f"{len(near)} races in the {cfg['warn_many_weeks']} weeks before {race['name']}. Run them as long runs at RPE {EASY_RPE} or lower. Racing one hard can cost you a week of training.",
            "can_set_all": bool(changeable), "can_undo": bool(undo)}


def set_all_easy(session, user_id, race_obj, settings: Optional[dict] = None) -> dict[str, Any]:
    """Planned C races near the A race go to RPE 6. Nothing else changes. The old values are kept for Undo."""
    from backend.models import Race

    race = rw.race_dict(race_obj)
    near = nearby_races(race, rw.load_races(session, user_id), settings)
    prior, changed = [], []
    for r in near:
        if str(r["priority"]).upper() == "C" and r["status"] == "planned" and (r.get("planned_rpe") or 0) > EASY_RPE:
            obj = session.get(Race, uuid.UUID(str(r["id"])))
            prior.append({"id": r["id"], "planned_rpe": obj.planned_rpe})
            obj.planned_rpe = EASY_RPE
            changed.append(r["id"])
    if prior:
        from backend.models import RevampLoadSettings

        undo = dict(_ui(session.get(RevampLoadSettings, user_id)).get("nearby_undo") or {})
        undo[race["id"]] = prior
        _write_ui(session, user_id, {"nearby_undo": undo})
    session.flush()
    return {"changed": changed, "can_undo": bool(prior)}


def undo_set_all(session, user_id, race_obj) -> dict[str, Any]:
    from backend.models import Race, RevampLoadSettings

    rid = str(race_obj.id)
    undo = dict(_ui(session.get(RevampLoadSettings, user_id)).get("nearby_undo") or {})
    prior = undo.pop(rid, None) or []
    restored = []
    for p in prior:
        obj = session.get(Race, uuid.UUID(p["id"]))
        if obj is not None and obj.user_id == user_id:
            obj.planned_rpe = p["planned_rpe"]
            restored.append(p["id"])
    _write_ui(session, user_id, {"nearby_undo": undo})
    return {"restored": restored}


def dismiss_nearby(session, user_id, race_obj, settings: Optional[dict] = None) -> dict[str, Any]:
    from backend.models import RevampLoadSettings

    race = rw.race_dict(race_obj)
    sig = signature(race, nearby_races(race, rw.load_races(session, user_id), settings))
    cur = dict(_ui(session.get(RevampLoadSettings, user_id)).get("nearby_dismissed") or {})
    cur[race["id"]] = sig
    _write_ui(session, user_id, {"nearby_dismissed": cur})
    return {"dismissed": True}


# ── After the race: temperature, asked once ──────────────────────────────────

def ask_temperature(session, user_id, race_obj, record_result: Optional[dict]) -> bool:
    from backend.models import RevampLoadSettings

    if race_obj.status != "done" and not race_obj.actual_time_seconds:
        return False
    if (record_result or {}).get("temperature_c") is not None:
        return False
    return str(race_obj.id) not in (_ui(session.get(RevampLoadSettings, user_id)).get("temp_skipped") or [])


def skip_temperature(session, user_id, race_obj) -> None:
    from backend.models import RevampLoadSettings

    cur = list(_ui(session.get(RevampLoadSettings, user_id)).get("temp_skipped") or [])
    if str(race_obj.id) not in cur:
        cur.append(str(race_obj.id))
    _write_ui(session, user_id, {"temp_skipped": cur})


# ── Home: the ready block on the Load balance card ───────────────────────────

def home_ready_block(session, user_id, today: date) -> Optional[dict[str, Any]]:
    """The nearest upcoming race that is inside its readiness window, as the compact block of board 24b part 3.
    None when no race is in its window (the card then stays as it is)."""
    from backend.models import Race
    from backend.services.race_readiness_checks import build_readiness

    races = rw.load_races(session, user_id)
    cand = [r for r in races if r["status"] == "planned" and readiness_window(r, today)["show"]]
    if not cand:
        return None
    race = min(cand, key=lambda r: rw._d(r["race_date"]))
    obj = session.get(Race, uuid.UUID(str(race["id"])))
    rd = build_readiness(session, user_id, obj, today)
    return {"race_id": race["id"], "race_name": race["name"], "verdict": rd["verdict"], "verdict_key": rd["verdict_key"],
            "ready_count": rd["ready_count"], "counted": rd["counted"], "next_step": rd["next_step"],
            "checks": [{"key": c["key"], "label": c["label"], "status": c["status"], "short": c["text"]} for c in rd["checks"]],
            "href": f"/v2/performance?tab=season&race={race['id']}"}
