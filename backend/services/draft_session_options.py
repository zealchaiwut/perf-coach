"""#2334 guided-draft options for ONE week (not the AI refinement options in ``draft_options.py``).

Options are what the athlete chose in the guided draft: which days run, how many runs, hours, strength, the
quality ladders in priority order, the long run and strides / plyo. They override the check-in inputs and the plan
settings for that week only and are stored with the week (``week_draft_options``); the settings are never written.

Shape rules live here (``normalize``), the mapping onto the owners reuses ``checkin_next_week.draft_settings``
(hours and "cannot train" days) and ``week_draft.draft_week`` (everything placed). Safety rules (max quality, 48 h
between hard days, blocked and recovery days, long-run growth cap) stay with the draft: an option that breaks one
is refused with a plain reason (``OptionError``) or placed as near as possible with a note.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import WeekDraftOptions
from backend.services import ladder_state, week_slots

DAY_VALUES = ("run", "long", "rest", "none")
LONG_VARIANTS = {"easy": "long_easy", "faster_finish": "long_progression", "race_pace": "long_race_pace"}
RUN_COUNT_MIN, RUN_COUNT_MAX = 3, 6
STRENGTH_MAX = 2
LONG_MIN_MINUTES = 30
HOURS_MAX = 30.0
KEYS = ("days", "run_count", "hours", "strength_sessions", "quality", "long_minutes", "long_variant", "strides", "plyo")
_DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class OptionError(ValueError):
    """An option is invalid or breaks a safety rule; ``str(e)`` is the plain reason shown to the athlete."""

    def __init__(self, reason: str, field: Optional[str] = None):
        super().__init__(reason)
        self.reason, self.field = reason, field


def _int(v: Any, field: str) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or int(v) != v:
        raise OptionError(f"{field} must be a whole number", field)
    return int(v)


def _days(raw: Any) -> list[str]:
    if isinstance(raw, dict):
        out: list[Optional[str]] = [None] * 7
        for k, v in raw.items():
            key = str(k).lower()[:3]
            idx = _DAY_NAMES.index(key) if key in _DAY_NAMES else (int(key) if key.isdigit() else -1)
            if not 0 <= idx <= 6:
                raise OptionError("days keys must be mon..sun or 0..6", "days")
            out[idx] = v
        if any(x is None for x in out):
            raise OptionError("days must give all seven weekdays", "days")
        raw = out
    if not isinstance(raw, list) or len(raw) != 7:
        raise OptionError("days must give all seven weekdays", "days")
    out2 = []
    for v in raw:
        if v not in DAY_VALUES:
            raise OptionError("each day must be run, long, rest or none", "days")
        out2.append(v)
    return out2


def normalize(raw: Any) -> dict[str, Any]:
    """Shape-check the options and return only the keys that were given (no options = quick draft)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise OptionError("options must be an object", "options")
    unknown = [k for k in raw if k not in KEYS]
    if unknown:
        raise OptionError("Unknown option: " + ", ".join(sorted(unknown)), unknown[0])
    out: dict[str, Any] = {}
    given = {k: v for k, v in raw.items() if v is not None}
    if "days" in given:
        out["days"] = _days(given["days"])
        if sum(1 for d in out["days"] if d == "long") > 1:
            raise OptionError("Only one day can be the long run", "days")
    if "run_count" in given:
        n = _int(given["run_count"], "run_count")
        if not RUN_COUNT_MIN <= n <= RUN_COUNT_MAX:
            raise OptionError(f"Runs per week must be {RUN_COUNT_MIN} to {RUN_COUNT_MAX}", "run_count")
        out["run_count"] = n
    if "hours" in given:
        h = given["hours"]
        if isinstance(h, bool) or not isinstance(h, (int, float)) or not 0 < h <= HOURS_MAX:
            raise OptionError(f"Hours must be more than 0 and at most {HOURS_MAX:g}", "hours")
        out["hours"] = float(h)
    if "strength_sessions" in given:
        n = _int(given["strength_sessions"], "strength_sessions")
        if not 0 <= n <= STRENGTH_MAX:
            raise OptionError(f"Strength sessions must be 0 to {STRENGTH_MAX}", "strength_sessions")
        out["strength_sessions"] = n
    if "quality" in given:
        q = given["quality"]
        if not isinstance(q, list) or any(x not in ladder_state.LADDER_SLOTS for x in q):
            raise OptionError("quality must be a list of " + ", ".join(ladder_state.LADDER_SLOTS), "quality")
        if len(set(q)) != len(q):
            raise OptionError("A ladder can only be listed once", "quality")
        out["quality"] = list(q)
    if "long_minutes" in given:
        m = _int(given["long_minutes"], "long_minutes")
        if not LONG_MIN_MINUTES <= m <= week_slots.LONG_MAX_MIN:
            raise OptionError(f"Long run must be {LONG_MIN_MINUTES} to {week_slots.LONG_MAX_MIN} min", "long_minutes")
        out["long_minutes"] = m
    if "long_variant" in given:
        if given["long_variant"] not in LONG_VARIANTS:
            raise OptionError("long_variant must be easy, faster_finish or race_pace", "long_variant")
        out["long_variant"] = given["long_variant"]
    for k in ("strides", "plyo"):
        if k in given:
            if not isinstance(given[k], bool):
                raise OptionError(f"{k} must be true or false", k)
            out[k] = given[k]
    return out


def checkin_view(options: dict[str, Any], checkin: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """The options laid over the check-in inputs, in the shape ``checkin_next_week.draft_settings`` reads
    (hours, blocked days). Options win; the plan settings are only read, never changed."""
    if not options or not ({"hours", "days"} & set(options)):
        return checkin
    out = dict(checkin or {})
    if "hours" in options:
        out["hours"] = options["hours"]
    if "days" in options:
        out["blocked"] = [{"day": i, "mode": "none"} for i, d in enumerate(options["days"]) if d == "none"]
    return out


def check_week_rules(options: dict[str, Any], *, phase: str, training_tss: float, n_quality_max: int) -> None:
    """Refusals that need the week: the maximum number of quality sessions and run days against run count."""
    q = options.get("quality")
    if q:
        if n_quality_max == 0:
            raise OptionError(f"No quality session fits a {phase.replace('_', ' ')} week", "quality")
        if len(q) > n_quality_max:
            raise OptionError(f"At most {n_quality_max} quality session{'s' if n_quality_max != 1 else ''} this week", "quality")
    days = options.get("days")
    if days is not None:
        runs = sum(1 for d in days if d in ("run", "long"))
        n = options.get("run_count")
        if n is not None and n > runs:
            raise OptionError(f"{n} runs need {n} run days, you marked {runs}", "run_count")
        if runs == 0 and n is None:
            return


# ── stored with the week ────────────────────────────────────────────────────

def save(db: Session, user_id: uuid.UUID, ws: date, options: dict[str, Any]) -> None:
    row = db.get(WeekDraftOptions, (user_id, ws))
    if not options:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(WeekDraftOptions(user_id=user_id, week_start=ws, options=options))
    else:
        row.options = options
    db.flush()


def load(db: Session, user_id: uuid.UUID, ws: date) -> Optional[dict[str, Any]]:
    row = db.get(WeekDraftOptions, (user_id, ws))
    return dict(row.options) if row is not None and row.options else None


# ── defaults: the answers quick draft would use ─────────────────────────────

def _round5(m: float) -> int:
    return int(round(m / 5.0)) * 5


def defaults(db: Session, user_id: uuid.UUID, ws: date) -> dict[str, Any]:
    """Starting answers for the guided draft: what quick draft would do for this week, from the owners."""
    from backend.services import week_draft as wd
    from backend.services.athlete_profile import athlete_profile
    from backend.services.v3_load_plan import merge_v3_settings, settings_from_row
    from backend.models import RevampLoadSettings
    from backend.utils.time import today_bangkok

    ws = wd.monday(ws)
    quick = wd.preview_week(db, user_id, ws)
    today = today_bangkok()
    fixed = wd.load_fixed_sessions(db, user_id, ws)
    cfg = merge_v3_settings(settings_from_row(db.get(RevampLoadSettings, user_id)))
    sessions = quick["sessions"]
    day_states: list[str] = []
    locked: list[Optional[dict]] = []  # #2373: days before today: what was done, never offered for change
    day_blocked: list[Optional[str]] = []  # #2344: the blocked range's label on a blocked day, else None
    for i in range(7):
        d = ((quick.get("days") or [None] * 7)[i] or {}) if quick.get("days") else {}
        iso = (ws + timedelta(days=i)).isoformat()
        todays = [s for s in sessions if str(s["planned_date"])[:10] == iso]
        fx_day = [f for f in fixed if f["planned_date"].isoformat() == iso and f["session_type"] != "rest"]
        todays = todays + [{**f, "structure": f["structure"]} for f in fx_day]
        past = ws + timedelta(days=i) < today
        locked.append(({"state": "done" if fx_day else "past", "names": [f["name"] for f in fx_day if f.get("name")],
                                           "types": [f["session_type"] for f in fx_day if f.get("name")]})
                      if past else None)
        day_blocked.append((d.get("label") or "Blocked") if d.get("phase") == "blocked" else None)
        if d.get("phase") == "blocked":
            day_states.append("none")
        elif any((s["structure"] or {}).get("run_subtype") == "longrun" for s in todays):
            day_states.append("long")
        elif any(s["session_type"] in ("run", "race") for s in todays):
            day_states.append("run")
        else:
            day_states.append("rest")
    runs = [s for s in sessions if s["session_type"] == "run"]
    n_runs_total = len(runs) + sum(1 for f in fixed if f["session_type"] == "run")  # #2373: done runs count
    long_s = next((s for s in runs if (s["structure"] or {}).get("run_subtype") == "longrun"), None)
    quality = [(s["structure"] or {}).get("slot") for s in sorted(runs, key=lambda x: str(x["planned_date"]))
               if (s["structure"] or {}).get("slot") in ladder_state.LADDER_SLOTS]
    n_q_max = week_slots.quality_count(quick["phase"], float(quick["training_tss"]))
    try:
        prof = athlete_profile(db, user_id, today_bangkok())
        th, zones, goal = prof["thresholds"], prof.get("zones"), prof.get("goal_pace")
        recent = (((prof.get("history") or {}).get("longest_run_4w")) or {}).get("minutes")
    except Exception:  # noqa: BLE001
        th, zones, goal, recent = {}, None, None, None
    state = ladder_state.get_state(db, user_id)
    ladders = []
    for slot in ladder_state.LADDER_SLOTS:
        cur = (state.get(slot) or {}).get("step")
        steps = []
        for sid in ladder_state.step_ids(slot):
            try:
                w = ladder_state._step_words(sid, th, zones, goal)
            except Exception:  # noqa: BLE001
                continue
            steps.append({"id": sid, "title": w["title"], "at": w["at"], "minutes": w["minutes"], "km": w["km"]})
        ladders.append({"slot": slot, "current": cur, "steps": steps})
    suggested = int((long_s or {}).get("structure", {}).get("duration_minutes") or 0) or None
    from backend.services import slot_catalog
    longest = week_slots.LONG_MAX_MIN
    if recent:
        longest = int(min(week_slots.LONG_MAX_MIN, slot_catalog.max_long_minutes(float(recent))))
    shorter = None
    if suggested:
        shorter = max(week_slots.LONG_MIN_MIN, min(_round5(suggested * 0.8), suggested))
        longest = max(longest, suggested)
    strength = sum(1 for s in sessions if s["session_type"] == "strength")
    return {
        "week_start": ws.isoformat(), "phase": quick["phase"],
        "days": day_states, "blocked_days": day_blocked, "locked_days": locked,
        # #2344: always the run and long-run days shown; below RUN_COUNT_MIN only when blocked days leave no room
        "run_count": min(RUN_COUNT_MAX, max(n_runs_total, sum(1 for d in day_states if d in ("run", "long")))),
        "hours": float(cfg.get("hours_available") or 0) or None,
        "strength_sessions": min(STRENGTH_MAX, strength),
        "quality": quality, "max_quality": n_q_max,
        "ladders": ladders,
        "long": {"shorter": shorter, "suggested": suggested, "longest": longest,
                 "variant": _variant_name((long_s or {}).get("structure", {}).get("variant"))},
        "strides": any(((s["structure"] or {}).get("variant") == "easy_strides") for s in runs),
        "plyo": any(s["session_type"] == "plyo" for s in sessions),
        "stored_options": load(db, user_id, ws),
    }


def _variant_name(v: Optional[str]) -> str:
    return {"long_progression": "faster_finish", "long_race_pace": "race_pace"}.get(v or "", "easy")
