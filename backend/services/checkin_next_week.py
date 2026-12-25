"""T-5 (#2281): the Next week block of the weekly check-in and what it does to next week's draft.

The check-in row's ``week_start`` is the week just finished; the block applies to ``week_start + 7``.
No maths lives in JS: targets come from v3_load_plan, the draft from week_draft, the feedback
signals from session_builder / ladder_state. This module only maps the inputs onto those owners.
"""
from __future__ import annotations

from backend.utils.duration import format_hours

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, RevampLoadSettings, WeeklyCheckIn

AREAS = ("calf", "achilles", "shin", "knee", "hip", "back")
SEVERITIES = ("light", "real")
FOCUS = ("normal", "easier", "push")
BLOCK_MODES = ("none", "easy")
FOCUS_EASIER = 0.85
FOCUS_PUSH = 1.05
BLOCK_LABEL = "Check-in"
_DAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_MODE_TXT = {"none": "no training", "easy": "easy only"}


def next_week_start(row_or_week: Any) -> date:
    ws = row_or_week.week_start if hasattr(row_or_week, "week_start") else row_or_week
    return ws + timedelta(days=7)


# ── validation / storage ────────────────────────────────────────────────────

def normalize_blocked(items: Any) -> list[dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list):
        raise ValueError("next_blocked must be a list")
    seen: dict[int, str] = {}
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("next_blocked items must be objects")
        day, mode = it.get("day"), it.get("mode") or "none"
        if isinstance(day, bool) or not isinstance(day, int) or not 0 <= day <= 6:
            raise ValueError("next_blocked day must be 0 (Mon) to 6 (Sun)")
        if mode not in BLOCK_MODES:
            raise ValueError("next_blocked mode must be none or easy")
        seen[day] = mode
    return [{"day": d, "mode": seen[d]} for d in sorted(seen)]


def normalize_soreness(items: Any) -> list[dict[str, str]]:
    if items is None:
        return []
    if not isinstance(items, list):
        raise ValueError("soreness must be a list")
    seen: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("soreness items must be objects")
        area, sev = it.get("area"), it.get("severity") or "light"
        if area == "none":
            continue
        if area not in AREAS:
            raise ValueError("soreness area must be one of " + ", ".join(AREAS) + ", none")
        if sev not in SEVERITIES:
            raise ValueError("soreness severity must be light or real")
        seen[area] = sev
    return [{"area": a, "severity": seen[a]} for a in AREAS if a in seen]


def normalize_hours(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        h = float(value)
    except (TypeError, ValueError):
        raise ValueError("next_hours must be a number") from None
    if not 0 < h <= 40:
        raise ValueError("next_hours must be between 0 and 40")
    return round(h, 1)


def normalize_focus(value: Any) -> Optional[str]:
    if value is None:
        return None
    if value not in FOCUS:
        raise ValueError("focus must be normal, easier or push")
    return value


def save_next_week(row: WeeklyCheckIn, **fields: Any) -> None:
    if "next_blocked" in fields:
        row.next_blocked = normalize_blocked(fields["next_blocked"])
    if "next_hours" in fields:
        row.next_hours = normalize_hours(fields["next_hours"])
    if "soreness" in fields:
        row.soreness = normalize_soreness(fields["soreness"])
    if "focus" in fields:
        row.focus = normalize_focus(fields["focus"])
    row.updated_at = datetime.now(timezone.utc)


def inputs_from_row(row: WeeklyCheckIn) -> dict[str, Any]:
    return {
        "blocked": normalize_blocked(row.next_blocked if isinstance(row.next_blocked, list) else []),
        "hours": float(row.next_hours) if row.next_hours is not None else None,
        "soreness": normalize_soreness(row.soreness if isinstance(row.soreness, list) else []),
        "focus": row.focus or "normal",
        "feet": row.feet, "bed_bucket": row.bed_bucket, "motivation": row.motivation,
    }


def inputs_from_body(row: WeeklyCheckIn, body: dict[str, Any]) -> dict[str, Any]:
    """Saved inputs with any unsaved fields from a preview request laid over them."""
    out = inputs_from_row(row)
    if "next_blocked" in body:
        out["blocked"] = normalize_blocked(body["next_blocked"])
    if "next_hours" in body:
        out["hours"] = normalize_hours(body["next_hours"])
    if "soreness" in body:
        out["soreness"] = normalize_soreness(body["soreness"])
    if "focus" in body:
        out["focus"] = normalize_focus(body["focus"]) or "normal"
    return out


def inputs_for_week(db: Session, user_id: uuid.UUID, week_start: date) -> Optional[dict[str, Any]]:
    """Inputs of the COMPLETED check-in that covers ``week_start`` (None = draft with defaults)."""
    row = (
        db.query(WeeklyCheckIn)
        .filter(WeeklyCheckIn.user_id == user_id, WeeklyCheckIn.week_start == week_start - timedelta(days=7),
                WeeklyCheckIn.completed_at.isnot(None))
        .first()
    )
    return inputs_from_row(row) if row is not None else None


# ── mapping onto the owners ─────────────────────────────────────────────────

def draft_settings(ci: Optional[dict[str, Any]], base: dict[str, Any], ws: date) -> dict[str, Any]:
    """Settings overrides for ONE week: hours, and this week's blocked days through the blocked-ranges owner."""
    if not ci:
        return {}
    out: dict[str, Any] = {}
    if ci.get("hours") is not None:
        out["hours_available"] = ci["hours"]
    if ci.get("blocked"):
        extra = [
            {"start": (ws + timedelta(days=b["day"])).isoformat(), "end": (ws + timedelta(days=b["day"])).isoformat(),
             "label": BLOCK_LABEL, "mode": b["mode"]}
            for b in ci["blocked"]
        ]
        out["blocked_ranges"] = list(extra) + [dict(x) for x in (base.get("blocked_ranges") or []) if isinstance(x, dict)]
    return out


def focus_adjust(training: float, target: float, focus: Optional[str], prev_ctl: float, max_ramp: float
                 ) -> tuple[float, float, Optional[str]]:
    """Easier ≈ −15%; Push +5% but never above the ramp limit (the load that raises CTL by max_ramp)."""
    if focus == "easier":
        new = training * FOCUS_EASIER
        return new, target + (new - training), "Easier week: about -15% target"
    if focus == "push":
        from backend.services.v3_load_plan import _tss_for_ctl

        cap = _tss_for_ctl(prev_ctl, prev_ctl + max_ramp)
        new = max(training, min(training * FOCUS_PUSH, cap))
        note = "Push a bit: +5% target" if new > training else "Push a bit: already at the ramp limit"
        return new, target + (new - training), note
    return training, target, None


def pain_flags_from(ci: Optional[dict[str, Any]]) -> list[dict[str, str]]:
    """Only REAL soreness feeds the feedback rules (no plyo, easy first quality); light is a notice."""
    return [{"area": s["area"], "severity": "real", "origin": "check-in"}
            for s in (ci or {}).get("soreness", []) if s["severity"] == "real"]


def light_notes(ci: Optional[dict[str, Any]]) -> list[str]:
    return [f"{s['area'].capitalize()} sore (light): check it, the draft is unchanged"
            for s in (ci or {}).get("soreness", []) if s["severity"] == "light"]


def layer2_with_checkin(layer2: dict[str, Any], ci: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Copy of layer-2 context whose profile inputs carry this check-in (never mutates the cached profile)."""
    if not ci:
        return layer2
    prof = dict(layer2.get("profile") or {})
    inputs = dict(prof.get("inputs") or {})
    flags = list(inputs.get("pain_flags") or [])
    have = {f.get("area") for f in flags if f.get("severity") == "real"}
    flags += [f for f in pain_flags_from(ci) if f["area"] not in have]
    inputs["pain_flags"] = flags
    base_ci = dict(inputs.get("checkin") or {})
    for k in ("feet", "bed_bucket", "motivation"):
        if ci.get(k) is not None:
            base_ci[k] = ci[k]
    inputs["checkin"] = base_ci or None
    prof["inputs"] = inputs
    return {**layer2, "profile": prof}


# ── completing the check-in drafts next week ────────────────────────────────

def week_has_kept_or_done(db: Session, user_id: uuid.UUID, ws: date) -> bool:
    from backend.services.week_draft import _is_user_kept

    rows = (
        db.query(PlannedSession)
        .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
                PlannedSession.planned_date <= ws + timedelta(days=6))
        .all()
    )
    return any(_is_user_kept(r) for r in rows)


def remember_refine_checked(db: Session, user_id: uuid.UUID, checked: bool) -> None:
    """Persist the Refine with AI checkbox per user (inside revamp_load_settings.phase)."""
    from backend.models import RevampLoadSettings

    r = db.get(RevampLoadSettings, user_id)
    if r is None:
        r = RevampLoadSettings(user_id=user_id)
        db.add(r)
    phase = dict(r.phase) if isinstance(r.phase, dict) else {}
    phase["ai_refine_checked"] = bool(checked)
    r.phase = phase
    db.flush()


def _queue_refinement(db: Session, user_id: uuid.UUID, ws: date) -> dict[str, Any]:
    """Optional layer 3 after the Python draft. Never raises: the draft is already saved."""
    from backend.services import refine_week_draft as rwd

    try:
        out = rwd.request_refinement(db, user_id, ws)
        return {"queued": True, "proposal_id": out.get("proposal_id"), "status": out.get("status")}
    except rwd.RefineDisabled:
        return {"queued": False, "reason": "disabled"}
    except rwd.RefineLimit:
        return {"queued": False, "reason": "limit"}
    except Exception:  # noqa: BLE001 - a queue failure must not undo the draft
        return {"queued": False, "reason": "error"}


def complete_and_draft(db: Session, user_id: uuid.UUID, row: WeeklyCheckIn, refine: bool = False) -> dict[str, Any]:
    """Draft the coming week from the saved inputs. A late check-in re-drafts only while nothing is kept or done.

    The draft is always Python. With ``refine`` the AI refinement is queued afterwards as a proposal.
    """
    from backend.services import week_draft as wd

    ws = next_week_start(row)
    if week_has_kept_or_done(db, user_id, ws):
        return {"drafted": False, "reason": "kept_or_done", "week_start": ws.isoformat()}
    wd.discard_week_drafts(db, user_id, ws)
    wd.apply_draft(db, user_id, ws, keep_user=True, checkin=inputs_from_row(row))
    row.drafted_at = datetime.now(timezone.utc)
    out = {"drafted": True, "reason": None, "week_start": ws.isoformat()}
    if refine:
        out["refinement"] = _queue_refinement(db, user_id, ws)
    return out


def mark_defaults_drafted(db: Session, user_id: uuid.UUID, ws: date) -> None:
    """The Monday job drafted ``ws`` with no completed check-in: record it so the board can say so."""
    prev = ws - timedelta(days=7)
    row = db.query(WeeklyCheckIn).filter(WeeklyCheckIn.user_id == user_id, WeeklyCheckIn.week_start == prev).first()
    if row is None:
        row = WeeklyCheckIn(user_id=user_id, week_start=prev, carried_changes=[])
        db.add(row)
    if row.drafted_at is None:
        row.drafted_at = datetime.now(timezone.utc)
    db.flush()


# ── board line ──────────────────────────────────────────────────────────────

def summary_parts(ci: dict[str, Any], default_hours: Optional[float] = None) -> list[str]:
    parts = []
    if ci.get("hours") is not None:
        parts.append(f"hours {format_hours(ci['hours'])}")
    for b in ci.get("blocked") or []:
        parts.append(f"{_DAY[b['day']]} {_MODE_TXT[b['mode']]}")
    for s in ci.get("soreness") or []:
        parts.append(f"{s['area']} {s['severity']}")
    parts.append({"easier": "Easier week", "push": "Push a bit"}.get(ci.get("focus"), "Normal focus"))
    return parts


def checkin_line(db: Session, user_id: uuid.UUID, ws: date) -> Optional[dict[str, Any]]:
    row = db.query(WeeklyCheckIn).filter(WeeklyCheckIn.user_id == user_id,
                                         WeeklyCheckIn.week_start == ws - timedelta(days=7)).first()
    if row is None or row.drafted_at is None:
        return None
    if row.completed_at is not None:
        return {"kind": "built", "text": "Built from your check-in: " + " · ".join(summary_parts(inputs_from_row(row)))}
    return {"kind": "defaults", "text": "Check-in not done · draft used defaults"}


# ── preview: what this changes ──────────────────────────────────────────────

def build_preview(db: Session, user_id: uuid.UUID, row: WeeklyCheckIn, ci: dict[str, Any]) -> dict[str, Any]:
    from backend.services import week_draft as wd
    from backend.utils.duration import format_duration, format_hours
    from backend.services.v3_load_plan import merge_v3_settings, settings_from_row

    ws = next_week_start(row)
    base = merge_v3_settings(settings_from_row(db.get(RevampLoadSettings, user_id)))
    default_hours = float(base.get("hours_available") or 0) or None
    res = wd.preview_week(db, user_id, ws, keep_user=True, checkin=ci, with_signals=True)
    sig = res.get("signals") or {}
    specs = [s for s in res["sessions"] if s.get("session_type") not in ("rest",)]
    planned_min = sum(float(s.get("minutes") or (s.get("structure") or {}).get("duration_minutes") or 0)
                      for s in specs if s.get("session_type") != "race")
    effects: list[dict[str, Any]] = []
    h = ci.get("hours")
    hv = h if h is not None else default_hours
    if hv is not None:
        same = h is None or (default_hours is not None and abs(h - default_hours) < 1e-9)
        effects.append({"key": "hours", "icon": "h", "title": f"Hours {format_hours(hv)}",
                        "detail": ("same as Plan settings" if same else f"Plan settings has {format_hours(default_hours)}" if default_hours else "set for this week")
                        + f" · the draft plans {format_duration(planned_min)}"})
    for b in ci.get("blocked") or []:
        effects.append({"key": "blocked", "icon": "x", "title": f"{_DAY[b['day']]} · {_MODE_TXT[b['mode']]}",
                        "detail": "this week only, through blocked dates"})
    for s in ci.get("soreness") or []:
        real = s["severity"] == "real"
        effects.append({"key": "soreness", "icon": "!", "title": f"{s['area'].capitalize()} · {s['severity']}",
                        "detail": ("rules: no plyo, the first quality becomes easy + strides" if real
                                   else "rules: notice only (real would remove plyo)")})
    feet, bed, mot = ci.get("feet"), ci.get("bed_bucket"), ci.get("motivation")
    changes = []
    if (feet or 0) >= 2:
        changes.append("no plyo")
    if bed == "0-2" or mot == "low":
        changes.append("the second quality becomes easy + strides")
    scores = " · ".join(x for x in (f"Feet {feet}" if feet is not None else None,
                                    f"sleep {bed}" if bed else None,
                                    f"motivation {mot}" if mot else None) if x)
    if scores:
        effects.append({"key": "scores", "icon": "✓" if not changes else "!", "title": scores,
                        "detail": "no change" if not changes else "rules: " + ", ".join(changes)})
    focus = ci.get("focus") or "normal"
    effects.append({"key": "focus", "icon": "◎",
                    "title": "Focus " + {"normal": "Normal", "easier": "Easier week", "push": "Push a bit"}[focus],
                    "detail": f"target {int(round(res['target_tss']))}" + (" from Season" if focus == "normal" else
                              f" · {res.get('focus_note') or ''}").rstrip(" ·")})
    effects.append({"key": "note", "icon": "✨", "title": "Note",
                    "detail": "only the AI refinement reads free text"})
    return {"week_start": ws.isoformat(), "effects": effects, "signals": sig.get("rows") or [],
            "two_in_a_row": sig.get("two_in_a_row") or [],
            "target_tss": res["target_tss"], "planned_tss": res["planned_tss"], "draft_notes": res["draft_notes"]}
