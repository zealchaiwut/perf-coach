"""POST /api/mobile/sync — apply queued phone ops (PWA P0-4)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Workout
from backend.services.body_log_store import patch_body_log
from backend.services.data_version import bump_data_version
from backend.services.muscle_load import recompute_strength_load_for_date
from backend.services.processed_mutations import apply_once
from backend.services.session_exercises import validate_sections
from backend.services.session_strength_save import apply_strength_session_fields, strength_type_allowed
from backend.services.session_tss import session_tss
from backend.services.session_versions import list_versions
from backend.services.worker_client import delegate_precompute, precompute_on_write_enabled
from backend.utils.time import today_bangkok

LEGACY_OPS = frozenset({"session_log", "session_meta", "weigh_in", "move_session", "review_session", "check_in"})
V2_KINDS = frozenset({
    "review.set_type", "review.set_rpe", "review.note", "review.confirm_suggested",
    "checkin.set", "strength.log_session", "gym.swap_recorded",
    "planned.keep_draft", "planned.discard_draft",
})
SUPPORTED_OPS = LEGACY_OPS | V2_KINDS

RES_UNPLANNED = "save_unplanned"
RES_NEW_DATE = "count_for_new_date"
CHECK_IN_FIELDS = ("resting_hr", "hrv", "sleep_hours", "sleep_quality", "energy", "mood", "notes")


def _parse_dt(raw) -> datetime:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if not raw:
        return datetime.now(timezone.utc)
    text = str(raw).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _as_uuid(value) -> Optional[uuid.UUID]:
    if value is None:
        return None
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def _server_version(session: Session, workout: Workout) -> dict[str, Any]:
    versions = list_versions(session, workout.id)
    latest = versions[0] if versions else None
    return {
        "workout_id": str(workout.id),
        "updated_at": workout.updated_at.isoformat() if workout.updated_at else None,
        "version_id": latest["id"] if latest else None,
        "exercises": workout.exercises_json,
        "name": workout.name,
        "remarks": workout.remarks,
    }


def _resolve_workout(
    session: Session, user_id, payload: dict, *, create: bool = True
) -> tuple[Optional[Workout], Optional[str]]:
    wid = _as_uuid(payload.get("workout_id") or payload.get("matched_workout_id"))
    if wid:
        w = session.get(Workout, wid)
        if w is None or w.user_id != user_id:
            return None, "workout not found"
        return w, None
    sid = _as_uuid(payload.get("session_id") or payload.get("planned_session_id"))
    planned = session.get(PlannedSession, sid) if sid else None
    resolution = payload.get("resolution")
    if resolution == RES_UNPLANNED:
        planned = None
    elif resolution == RES_NEW_DATE and planned is not None and planned.user_id == user_id:
        payload = {**payload, "date": planned.planned_date.isoformat()}
    if planned is not None and planned.user_id == user_id and planned.matched_workout_id:
        w = session.get(Workout, planned.matched_workout_id)
        if w is not None:
            return w, None
    day_raw = payload.get("date") or payload.get("workout_date")
    try:
        day = date.fromisoformat(str(day_raw)) if day_raw else today_bangkok()
    except ValueError:
        return None, "invalid date"
    if not create:
        return None, None
    name = (payload.get("name") or "Strength").strip() or "Strength"
    w = Workout(
        user_id=user_id,
        workout_date=day,
        name=name[:200],
        workout_type="strength",
        source="manual",  # the workouts source check constraint has no "pwa"
    )
    session.add(w)
    session.flush()
    if planned is not None and planned.user_id == user_id:
        planned.matched_workout_id = w.id
        planned.status = "done_manual"
    return w, None


def _has_completed_set(exercises: list) -> bool:
    """A set counts when the phone ticked it: done_at, or any done_* value (timed and bodyweight sets included)."""
    def sets_of(item):
        if not isinstance(item, dict):
            return
        yield from (st for st in (item.get("sets") or []) if isinstance(st, dict))
        for ex in item.get("exercises") or []:  # session_v2 sections
            yield from sets_of(ex)

    for item in exercises:
        for st in sets_of(item):
            if st.get("done_at") or any(st.get(k) for k in ("done_reps", "done_kg", "done_time_s")):
                return True
    return False


def _apply_session_log(session: Session, user_id, payload: dict) -> dict[str, Any]:
    exercises = payload.get("exercises") or payload.get("sections") or []
    if not isinstance(exercises, list):
        raise ValueError("exercises must be a list")
    if not _has_completed_set(exercises):
        raise ValueError("No completed set in this session log, so nothing was saved. Tick at least one set.")
    section_errors = validate_sections(exercises)
    if section_errors:
        raise ValueError("; ".join(section_errors))
    workout, err = _resolve_workout(session, user_id, payload)
    if err or workout is None:
        raise ValueError(err or "workout not found")
    if not strength_type_allowed(workout.workout_type or ""):
        workout.workout_type = "strength"
    duration = payload.get("duration_seconds")
    effort = payload.get("session_rpe") or payload.get("session_effort")
    apply_strength_session_fields(
        session,
        workout,
        exercises=exercises,
        duration_seconds=int(duration) if duration is not None else workout.duration_seconds,
        session_effort=int(effort) if effort is not None else workout.session_effort,
        strength_tss_method=payload.get("strength_tss_method"),
        record_version=True,
        enqueue_replay=True,
    )
    if payload.get("notes"):
        workout.remarks = str(payload["notes"])[:2000]
    if payload.get("name"):
        workout.name = str(payload["name"])[:200]
    tss_block = session_tss(workout, session=session, exercises=exercises)
    bump_data_version(session, user_id)
    try:
        recompute_strength_load_for_date(user_id, workout.workout_date)
    except Exception:
        pass
    queued = False
    if precompute_on_write_enabled():
        res = delegate_precompute(str(user_id), dates=[workout.workout_date])
        queued = bool((res or {}).get("queued"))
    if not queued:
        try:
            from backend.services.precompute import precompute_user

            precompute_user(str(user_id), dates=[workout.workout_date])
        except Exception:
            pass
    versions = list_versions(session, workout.id)
    if payload.get("apply_to_future"):
        from backend.services.session_template_overrides import upsert_from_edit_log

        upsert_from_edit_log(
            session,
            user_id,
            str(payload.get("template_key") or payload.get("name") or ""),
            payload.get("edit_log") or [],
        )
    return {
        "workout_id": str(workout.id),
        "version_id": versions[0]["id"] if versions else None,
        "tss": tss_block.get("tss"),
        "apply_to_future": bool(payload.get("apply_to_future")),
    }


def plan_conflict(session: Session, user_id, payload: dict) -> Optional[dict[str, Any]]:
    """Moved-plan rule: the planned session the phone logged against changed on the web.

    Returns ``{reason, message, choices, plan}`` or None. A resolution already
    chosen on the phone (a follow-up mutation) is never a conflict again.
    """
    if payload.get("resolution") in (RES_UNPLANNED, RES_NEW_DATE):
        return None
    sid = _as_uuid(payload.get("session_id") or payload.get("planned_session_id"))
    if sid is None or _as_uuid(payload.get("workout_id") or payload.get("matched_workout_id")):
        return None
    seen_date = payload.get("planned_date")
    seen_updated = payload.get("plan_updated_at")
    if not seen_date and not seen_updated:
        return None  # the phone did not record what it saw; nothing to compare
    planned = session.get(PlannedSession, sid)
    if planned is not None and planned.user_id != user_id:
        planned = None
    if planned is None:
        return {
            "reason": "plan_deleted",
            "message": "The planned session was deleted on the web while you trained.",
            "choices": [{"id": RES_UNPLANNED, "label": "Save as unplanned"}],
            "plan": None,
        }
    moved = bool(seen_date) and planned.planned_date.isoformat() != str(seen_date)[:10]
    edited = False
    if seen_updated and planned.updated_at is not None:
        edited = planned.updated_at > _parse_dt(seen_updated)
    if not moved and not edited:
        return None
    new_day = planned.planned_date
    return {
        "reason": "plan_moved" if moved else "plan_edited",
        "message": (
            f"The plan was changed on the web while you trained ({seen_date} → moved to {new_day.isoformat()})."
            if moved
            else "The plan was edited on the web while you trained."
        ),
        "choices": [
            {"id": RES_UNPLANNED, "label": "Save as unplanned"},
            {"id": RES_NEW_DATE, "label": f"Count for {new_day.isoformat()} plan", "date": new_day.isoformat()},
        ],
        "plan": {"id": str(planned.id), "planned_date": new_day.isoformat(), "name": planned.name},
    }


def _desktop_edited_after(session: Session, workout: Workout, base_version: Optional[str]) -> bool:
    if not base_version:
        return False
    versions = list_versions(session, workout.id)
    if not versions:
        return False
    latest = versions[0]
    return str(latest["id"]) != str(base_version)


def _apply_session_meta(session: Session, user_id, payload: dict, created_at: datetime) -> dict[str, Any]:
    workout, err = _resolve_workout(session, user_id, payload)
    if err or workout is None:
        raise ValueError(err or "workout not found")
    incoming = _parse_dt(payload.get("updated_at") or created_at)
    current = workout.updated_at
    if current is not None and current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if current is not None and current > incoming:
        return {"applied": False, "reason": "older_meta", "workout_id": str(workout.id)}
    if payload.get("name"):
        workout.name = str(payload["name"])[:200]
    if "notes" in payload:
        workout.remarks = (str(payload["notes"])[:2000] if payload["notes"] else None)
    workout.updated_at = incoming
    bump_data_version(session, user_id)
    return {"workout_id": str(workout.id), "name": workout.name}


def _apply_move_session(session: Session, user_id, payload: dict) -> dict[str, Any]:
    sid = _as_uuid(payload.get("session_id") or payload.get("planned_session_id"))
    day_raw = payload.get("planned_date") or payload.get("date")
    if sid is None or not day_raw:
        raise ValueError("session_id and planned_date are required")
    try:
        day = date.fromisoformat(str(day_raw)[:10])
    except ValueError:
        raise ValueError("invalid date")
    row = session.get(PlannedSession, sid)
    if row is None or row.user_id != user_id:
        raise ValueError("session not found")
    row.planned_date = day
    bump_data_version(session, user_id)
    return {"session_id": str(row.id), "planned_date": day.isoformat()}


class _Rejected(ValueError):
    def __init__(self, error: str, field: Optional[str] = None):
        super().__init__(error)
        self.error = error
        self.field = field


class _Conflict(Exception):
    def __init__(self, workout: Optional[Workout], detail: Optional[dict] = None):
        super().__init__("conflict")
        self.workout = workout
        self.detail = detail


def _own_workout(session: Session, user_id, payload: dict) -> Workout:
    wid = _as_uuid(payload.get("workout_id") or payload.get("matched_workout_id"))
    if wid is None:
        raise _Rejected("workout_id is required", "workout_id")
    w = session.get(Workout, wid)
    if w is None or w.user_id != user_id:
        raise _Rejected("workout not found", "workout_id")
    return w


def _record(workout: Workout) -> dict[str, Any]:
    return {
        "workout_id": str(workout.id),
        "run_subtype": workout.run_subtype,
        "session_effort": workout.session_effort,
        "remarks": workout.remarks,
        "reviewed_at": workout.reviewed_at.isoformat() if workout.reviewed_at else None,
        "version": workout.updated_at.isoformat() if workout.updated_at else None,
    }


_REVIEW_KINDS = ("review.set_type", "review.set_rpe", "review.note", "review.confirm_suggested", "review.bundle")


def _review_newer_wins(workout: Workout, when: datetime) -> Optional[dict[str, Any]]:
    """#2238 rule: a web edit newer than the phone's op wins; report what was kept."""
    current = workout.updated_at
    if current is not None and current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if current is None or current <= when:
        return None
    return {
        "applied": False,
        "reason": "web_newer",
        "workout_id": str(workout.id),
        "kept": {
            "run_subtype": workout.run_subtype,
            "session_effort": workout.session_effort,
            "notes": workout.remarks,
            "updated_at": current.isoformat(),
        },
    }


def _set_type(w: Workout, raw) -> None:
    from backend.services.workout_review import canonical_run_subtype

    if raw is None or (isinstance(raw, str) and not raw.strip()):
        w.run_subtype = None
        return
    canon = canonical_run_subtype(raw)
    if canon is None:
        raise _Rejected("run_subtype must be one of: easy, interval, longrun, race, tempo", "type")
    w.run_subtype = canon


def _set_rpe(session: Session, w: Workout, rpe) -> None:
    from backend.services.workout_review import valid_effort

    if rpe is None:
        w.session_effort = None
        return
    try:
        w.session_effort = valid_effort(rpe)
    except ValueError as exc:
        raise _Rejected(str(exc), "rpe")


def _set_note(w: Workout, notes) -> None:
    w.remarks = (str(notes).strip()[:2000] or None) if notes else None


def _review(session: Session, user_id, kind: str, payload: dict, when: datetime) -> dict[str, Any]:
    """One review handler for the v2 review.* kinds and the legacy review_session op."""
    w = _own_workout(session, user_id, payload)
    kept = _review_newer_wins(w, when)
    if kept is not None:
        return kept
    if kind == "review.set_type":
        _set_type(w, payload.get("type", payload.get("run_subtype")))
    elif kind == "review.set_rpe":
        _set_rpe(session, w, payload.get("rpe", payload.get("session_effort")))
    elif kind == "review.note":
        _set_note(w, payload.get("notes", payload.get("remarks")))
    elif kind == "review.confirm_suggested":
        from backend.services.workout_review import mark_reviewed

        if payload.get("type") or payload.get("run_subtype"):
            _set_type(w, payload.get("type") or payload.get("run_subtype"))
        mark_reviewed(session, w)
    else:  # review.bundle (legacy review_session): any of type / rpe / notes
        sub = payload.get("run_subtype") or payload.get("type")
        if sub:
            try:
                _set_type(w, sub)
            except _Rejected:
                pass  # legacy: an unknown subtype is ignored, other fields still apply
        rpe = payload.get("rpe") or payload.get("session_effort")
        if rpe is not None:
            try:
                _set_rpe(session, w, rpe)
            except _Rejected:
                pass
        if "notes" in payload or "remarks" in payload:
            _set_note(w, payload.get("notes", payload.get("remarks")))
        if payload.get("reviewed"):  # phone Save and next (#2365): same as the web review card's Save
            from backend.services.workout_review import mark_reviewed

            mark_reviewed(session, w)
    if payload.get("link") or payload.get("planned_id"):
        from backend.services.plan_link import PlanLinkConflict, apply_review_link
        from backend.utils.time import today_bangkok

        body = dict(payload)
        if body.get("planned_id") and not body.get("link"):
            body["link"] = "set"
        try:
            apply_review_link(session, user_id, w, body, today_bangkok())
        except PlanLinkConflict as exc:
            raise _Rejected(exc.detail, "planned_id")
    w.updated_at = when
    bump_data_version(session, user_id)
    session.flush()
    if kind in ("review.set_rpe", "review.bundle"):
        try:
            from backend.services.strength_tss import apply_effort_time_tss

            apply_effort_time_tss(session, w)
        except Exception:
            pass
    return _record(w)


def _wellness(session: Session, user_id, day: date, payload: dict, when: datetime) -> dict[str, Any]:
    """Field-by-field last-write-wins against the day's daily_metrics row (#2238).

    ``base`` holds the values the phone saw when it started the check-in; a field
    whose server value differs from both base and the new value was changed on the
    web meanwhile. The later write (by ``updated_at`` / op time) wins per field,
    and every overridden or kept field is reported.
    """
    from backend.models import DailyMetric

    incoming = {k: payload[k] for k in CHECK_IN_FIELDS if payload.get(k) is not None}
    if not incoming:
        return {}
    base = payload.get("base") or {}
    row = (
        session.query(DailyMetric)
        .filter(DailyMetric.user_id == user_id, DailyMetric.metric_date == day)
        .first()
    )
    if row is None:
        row = DailyMetric(user_id=user_id, metric_date=day)
        session.add(row)
        session.flush()
    server_changed_at = row.updated_at
    if server_changed_at is not None and server_changed_at.tzinfo is None:
        server_changed_at = server_changed_at.replace(tzinfo=timezone.utc)
    web_newer = server_changed_at is not None and server_changed_at > when
    overwritten, kept = [], []
    for field, new in incoming.items():
        cur = getattr(row, field)
        cur_cmp = float(cur) if field == "sleep_hours" and cur is not None else cur
        changed_on_web = field in base and cur_cmp is not None and cur_cmp != base.get(field)
        if changed_on_web and cur_cmp != new:
            if web_newer:
                kept.append({"field": field, "kept": cur_cmp, "phone": new})
                continue
            overwritten.append({"field": field, "replaced": cur_cmp, "with": new})
        setattr(row, field, new)
    row.updated_at = max(when, server_changed_at) if web_newer else when
    kept_fields = {k["field"] for k in kept}
    return {"fields": [f for f in incoming if f not in kept_fields], "overwritten": overwritten, "kept": kept}


def _checkin(session: Session, user_id, payload: dict, when: datetime) -> dict[str, Any]:
    """checkin.set / check_in / weigh_in: body-log fields via the web service, wellness field-by-field."""
    day_raw = payload.get("date")
    try:
        day = date.fromisoformat(str(day_raw)[:10]) if day_raw else today_bangkok()
    except ValueError:
        raise _Rejected("invalid date", "date")
    kwargs: dict[str, Any] = {}
    for field, cast in (("weight_kg", float), ("feet", int), ("steps", int)):
        val = payload.get(field, payload.get("kg") if field == "weight_kg" else None)
        if val is None:
            continue
        try:
            kwargs[field] = cast(val)
        except (TypeError, ValueError):
            raise _Rejected(f"invalid {field}", field)
    if "feet" in kwargs and not (0 <= kwargs["feet"] <= 3):
        raise _Rejected("feet must be 0-3", "feet")
    if "steps" in kwargs and kwargs["steps"] < 0:
        raise _Rejected("steps must be >= 0", "steps")
    if "weight_kg" in kwargs and kwargs["weight_kg"] <= 0:
        raise _Rejected("weight_kg must be > 0", "weight_kg")
    ticks = payload.get("ticks")
    if ticks is not None:
        from backend.services import checkin_checklist as _cc
        if not isinstance(ticks, dict) or any(k not in _cc.ITEMS for k in ticks):
            raise _Rejected("unknown checklist item", "ticks")
        kwargs["ticks"] = {k: bool(v) for k, v in ticks.items()}
    if not kwargs and not any(payload.get(k) is not None for k in CHECK_IN_FIELDS):
        raise _Rejected("nothing to set", "weight_kg")
    out: dict[str, Any] = {"date": day.isoformat(), **kwargs}
    if kwargs:
        patch_body_log(session, user_id, day, **kwargs)
    out.update(_wellness(session, user_id, day, payload, when))
    bump_data_version(session, user_id)
    out["version"] = day.isoformat()
    return out


def _log_session(session: Session, user_id, payload: dict, base_version) -> dict[str, Any]:
    """strength.log_session / session_log: moved-plan and edited-on-web conflicts, then the web's save path."""
    pc = plan_conflict(session, user_id, payload)
    if pc is not None:
        raise _Conflict(None, pc)
    workout, err = _resolve_workout(session, user_id, payload, create=False)
    if err:
        raise _Rejected(err, "workout_id")
    if workout is not None and _desktop_edited_after(session, workout, base_version):
        raise _Conflict(workout)
    try:
        res = _apply_session_log(session, user_id, payload)
    except _Rejected:
        raise
    except ValueError as exc:
        raise _Rejected(str(exc), "exercises")
    res["version"] = res.get("version_id")
    return res


def _swap(session: Session, user_id, payload: dict) -> dict[str, Any]:
    from backend.services.session_template_overrides import upsert_from_edit_log

    frm = str(payload.get("from") or "").strip()
    to = str(payload.get("to") or payload.get("replacement") or "").strip()
    key = str(payload.get("template_key") or "").strip()
    if not frm:
        raise _Rejected("from is required", "from")
    if not to:
        raise _Rejected("to is required", "to")
    if not key:
        raise _Rejected("template_key is required", "template_key")
    n = upsert_from_edit_log(session, user_id, key, [{"type": "swap", "from": frm, "to": to}])
    session.flush()
    bump_data_version(session, user_id)
    return {"template_key": key, "from": frm.lower(), "to": to, "recorded": n}


def _draft_row(session, user_id, payload):
    sid = _as_uuid(payload.get("session_id") or payload.get("planned_session_id"))
    if sid is None:
        raise _Rejected("session_id is required", "session_id")
    row = session.get(PlannedSession, sid)
    if row is None or row.user_id != user_id:
        raise _Rejected("session not found", "session_id")
    if (row.plan_source or "") != "draft":
        raise _Rejected("Session is not a draft", "session_id")
    return row


def _keep_draft(session: Session, user_id, payload: dict) -> dict[str, Any]:
    from backend.services.week_draft import accept_draft_row

    row = _draft_row(session, user_id, payload)
    new_date = None
    if payload.get("planned_date"):
        try:
            new_date = date.fromisoformat(str(payload["planned_date"])[:10])
        except ValueError:
            raise _Rejected("invalid date", "planned_date")
    accept_draft_row(row, new_date)
    session.flush()
    bump_data_version(session, user_id)
    return {"session_id": str(row.id), "plan_source": row.plan_source, "planned_date": row.planned_date.isoformat()}


def _discard_draft(session: Session, user_id, payload: dict) -> dict[str, Any]:
    from backend.services.week_draft import discard_week_drafts

    if payload.get("week_start") and not (payload.get("session_id") or payload.get("planned_session_id")):
        try:
            ws = date.fromisoformat(str(payload["week_start"])[:10])
        except ValueError:
            raise _Rejected("week_start must be YYYY-MM-DD", "week_start")
        ws = ws - timedelta(days=ws.weekday())
        n = discard_week_drafts(session, user_id, ws)
        bump_data_version(session, user_id)
        return {"week_start": ws.isoformat(), "discarded": n}
    row = _draft_row(session, user_id, payload)
    sid = str(row.id)
    session.delete(row)
    session.flush()
    bump_data_version(session, user_id)
    return {"session_id": sid, "discarded": 1}


# Legacy op -> the one handler it shares with a v2 kind.
LEGACY_TO_KIND = {
    "session_log": "strength.log_session",
    "weigh_in": "checkin.set",
    "check_in": "checkin.set",
    "review_session": "review.bundle",
}


def _dispatch(session: Session, user_id, op_type: str, payload: dict, created_at: datetime, base_version) -> dict[str, Any]:
    kind = LEGACY_TO_KIND.get(op_type, op_type)
    if kind in _REVIEW_KINDS:
        when = _parse_dt(payload.get("updated_at") or created_at)
        return _review(session, user_id, kind, payload, when)
    if kind == "checkin.set":
        return _checkin(session, user_id, payload, _parse_dt(payload.get("updated_at") or created_at))
    if kind == "strength.log_session":
        return _log_session(session, user_id, payload, base_version)
    if kind == "gym.swap_recorded":
        return _swap(session, user_id, payload)
    if kind == "planned.keep_draft":
        return _keep_draft(session, user_id, payload)
    if kind == "planned.discard_draft":
        return _discard_draft(session, user_id, payload)
    if kind == "session_meta":
        return _apply_session_meta(session, user_id, payload, created_at)
    if kind == "move_session":
        return _apply_move_session(session, user_id, payload)
    raise _Rejected(f"unsupported op_type {op_type}", "kind")


def _conflict_row(session: Session, conflict: _Conflict, base: dict) -> dict[str, Any]:
    row = {
        **base,
        "status": "conflict",
        "server_version": _server_version(session, conflict.workout) if conflict.workout is not None else None,
    }
    if conflict.detail:
        row.update(
            reason=conflict.detail["reason"],
            message=conflict.detail["message"],
            choices=conflict.detail["choices"],
            plan=conflict.detail["plan"],
        )
    else:
        row.update(
            reason="web_edited",
            message="This session was edited on the web while you trained.",
            choices=[{"id": "keep_phone", "label": "Keep phone version"}, {"id": "use_server", "label": "Use server version"}],
        )
    return row


def apply_op(session: Session, user_id, op: dict[str, Any]) -> dict[str, Any]:
    op_type = str(op.get("op_type") or op.get("kind") or "")
    v2 = op_type in V2_KINDS
    mid = op.get("client_mutation_id")
    if not mid:
        return {"status": "rejected" if v2 else "invalid", "error": "client_mutation_id is required", "op_type": op_type, "kind": op_type, "field": "client_mutation_id"}
    if op_type not in SUPPORTED_OPS:
        return {"status": "invalid", "error": f"unsupported op_type {op_type}", "client_mutation_id": str(mid), "op_type": op_type, "kind": op_type, "field": "kind"}
    if _as_uuid(mid) is None:
        return {"status": "rejected", "error": "client_mutation_id must be a uuid", "client_mutation_id": str(mid), "op_type": op_type, "kind": op_type, "field": "client_mutation_id"}
    payload = op.get("payload") or {}
    created_at = _parse_dt(op.get("created_at"))
    base_version = op.get("base_version")
    base = {"client_mutation_id": str(mid), "op_type": op_type}
    if v2:
        base["kind"] = op_type

    def _run():
        result = _dispatch(session, user_id, op_type, payload, created_at, base_version)
        if v2:
            if result.get("reason") == "web_newer" and result.get("applied") is False:
                return {"status": "conflict", "reason": "web_newer", "record": None, "kept": result["kept"],
                        "choices": [{"id": "keep_phone", "label": "Keep phone version"}, {"id": "use_server", "label": "Keep web version"}]}
            return {"status": "ok", "record": result, "version": result.get("version")}
        return result

    try:
        stored = apply_once(session, user_id, mid, op_type, _run)
    except _Conflict as conflict:
        return _conflict_row(session, conflict, base)
    except _Rejected as r:
        if v2:
            return {**base, "status": "rejected", "error": r.error, "field": r.field}
        return {**base, "status": "invalid", "error": str(r)}
    except ValueError as exc:
        if v2:
            return {**base, "status": "rejected", "error": str(exc), "field": None}
        return {**base, "status": "invalid", "error": str(exc)}
    if stored is None:
        return {**base, "status": "duplicate"}
    if v2:
        try:
            from backend.services import home_cache

            home_cache.invalidate(user_id)
        except Exception:
            pass
        return {**base, **stored}
    return {**base, "status": "applied", "result": stored}


def apply_ops(session: Session, user_id, ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(ops or [], key=lambda o: _parse_dt(o.get("created_at")))
    seen_before = set()
    from backend.models import ProcessedMutation

    existing = {
        str(r.client_mutation_id)
        for r in session.query(ProcessedMutation)
        .filter(ProcessedMutation.user_id == user_id)
        .all()
        if r.result is not None
    }
    out = []
    for op in ordered:
        mid = str(op.get("client_mutation_id") or "")
        was_seen = mid in existing
        row = apply_op(session, user_id, op)
        if was_seen and row.get("status") == "applied" and row.get("op_type") in LEGACY_OPS:
            row["status"] = "duplicate"
        if row.get("status") in ("applied", "duplicate") and mid:
            existing.add(mid)
        out.append(row)
        seen_before.add(mid)
    return out
