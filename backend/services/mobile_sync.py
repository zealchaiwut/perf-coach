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

LEGACY_OPS = frozenset({"session_log", "session_meta", "weigh_in", "move_session", "review_session"})
V2_KINDS = frozenset({
    "review.set_type", "review.set_rpe", "review.note", "review.confirm_suggested",
    "checkin.set", "strength.log_session", "gym.swap_recorded",
    "planned.keep_draft", "planned.discard_draft",
})
SUPPORTED_OPS = LEGACY_OPS | V2_KINDS

_RUN_SUBTYPE_VALUES = {"interval", "longrun", "easy", "tempo", "race"}
_RUN_SUBTYPE_ALIASES = {
    "intervals": "interval",
    "long": "longrun",
    "long_run": "longrun",
    "long-run": "longrun",
}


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


def _resolve_workout(session: Session, user_id, payload: dict) -> tuple[Optional[Workout], Optional[str]]:
    wid = _as_uuid(payload.get("workout_id") or payload.get("matched_workout_id"))
    if wid:
        w = session.get(Workout, wid)
        if w is None or w.user_id != user_id:
            return None, "workout not found"
        return w, None
    sid = _as_uuid(payload.get("session_id") or payload.get("planned_session_id"))
    planned = session.get(PlannedSession, sid) if sid else None
    if planned is not None and planned.user_id == user_id and planned.matched_workout_id:
        w = session.get(Workout, planned.matched_workout_id)
        if w is not None:
            return w, None
    day_raw = payload.get("date") or payload.get("workout_date")
    try:
        day = date.fromisoformat(str(day_raw)) if day_raw else today_bangkok()
    except ValueError:
        return None, "invalid date"
    name = (payload.get("name") or "Strength").strip() or "Strength"
    w = Workout(
        user_id=user_id,
        workout_date=day,
        name=name[:200],
        workout_type="strength",
        source="manual",
    )
    session.add(w)
    session.flush()
    if planned is not None and planned.user_id == user_id:
        planned.matched_workout_id = w.id
        planned.status = "done_manual"
    return w, None


def _apply_session_log(session: Session, user_id, payload: dict) -> dict[str, Any]:
    exercises = payload.get("exercises") or payload.get("sections") or []
    if not isinstance(exercises, list):
        raise ValueError("exercises must be a list")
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


def _canon_subtype(value) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().lower()
    if not key or key == "strength":
        return None
    key = _RUN_SUBTYPE_ALIASES.get(key, key)
    return key if key in _RUN_SUBTYPE_VALUES else None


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


def _apply_review_session(session: Session, user_id, payload: dict, created_at: datetime) -> dict[str, Any]:
    workout, err = _resolve_workout(session, user_id, payload)
    if err or workout is None:
        raise ValueError(err or "workout not found")
    incoming = _parse_dt(payload.get("updated_at") or created_at)
    current = workout.updated_at
    if current is not None and current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if current is not None and current > incoming:
        return {"applied": False, "reason": "older_meta", "workout_id": str(workout.id)}
    subtype = _canon_subtype(payload.get("run_subtype") or payload.get("type"))
    if subtype:
        workout.run_subtype = subtype
    rpe = payload.get("rpe") or payload.get("session_effort")
    if rpe is not None:
        try:
            workout.session_effort = int(rpe)
        except (TypeError, ValueError):
            pass
    if "notes" in payload or "remarks" in payload:
        notes = payload.get("notes", payload.get("remarks"))
        workout.remarks = (str(notes)[:2000] if notes else None)
    workout.updated_at = incoming
    bump_data_version(session, user_id)
    return {
        "workout_id": str(workout.id),
        "run_subtype": workout.run_subtype,
        "session_effort": workout.session_effort,
    }


def _apply_weigh_in(session: Session, user_id, payload: dict) -> dict[str, Any]:
    day_raw = payload.get("date")
    kg = payload.get("kg") or payload.get("weight_kg")
    if kg is None:
        raise ValueError("kg is required")
    try:
        day = date.fromisoformat(str(day_raw)) if day_raw else today_bangkok()
        weight = float(kg)
    except (TypeError, ValueError):
        raise ValueError("invalid weigh_in")
    patch_body_log(session, user_id, day, weight_kg=weight)
    bump_data_version(session, user_id)
    return {"date": day.isoformat(), "kg": weight}


class _Rejected(Exception):
    def __init__(self, error: str, field: Optional[str] = None):
        super().__init__(error)
        self.error = error
        self.field = field


def _own_workout(session: Session, user_id, payload: dict) -> Workout:
    wid = _as_uuid(payload.get("workout_id"))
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


def _touch(session: Session, user_id, workout: Workout) -> None:
    workout.updated_at = datetime.now(timezone.utc)
    bump_data_version(session, user_id)
    session.flush()


def _v2_review_set_type(session, user_id, payload, created_at):
    from backend.services.workout_review import canonical_run_subtype

    w = _own_workout(session, user_id, payload)
    raw = payload.get("type", payload.get("run_subtype"))
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        w.run_subtype = None  # same as PATCH with an empty run_subtype
    else:
        canon = canonical_run_subtype(raw)
        if canon is None:
            raise _Rejected("run_subtype must be one of: easy, interval, longrun, race, tempo", "type")
        w.run_subtype = canon
    _touch(session, user_id, w)
    return _record(w)


def _v2_review_set_rpe(session, user_id, payload, created_at):
    from backend.services.workout_review import valid_effort

    w = _own_workout(session, user_id, payload)
    rpe = payload.get("rpe", payload.get("session_effort"))
    if rpe is None:
        w.session_effort = None
    else:
        try:
            w.session_effort = valid_effort(rpe)
        except ValueError as exc:
            raise _Rejected(str(exc), "rpe")
    _touch(session, user_id, w)
    try:
        from backend.services.strength_tss import apply_effort_time_tss

        apply_effort_time_tss(session, w)
    except Exception:
        pass
    return _record(w)


def _v2_review_note(session, user_id, payload, created_at):
    w = _own_workout(session, user_id, payload)
    notes = payload.get("notes", payload.get("remarks"))
    w.remarks = (str(notes).strip()[:2000] or None) if notes else None
    _touch(session, user_id, w)
    return _record(w)


def _v2_review_confirm(session, user_id, payload, created_at):
    from backend.services.workout_review import canonical_run_subtype, mark_reviewed

    w = _own_workout(session, user_id, payload)
    if payload.get("type") or payload.get("run_subtype"):
        canon = canonical_run_subtype(payload.get("type") or payload.get("run_subtype"))
        if canon is None:
            raise _Rejected("run_subtype must be one of: easy, interval, longrun, race, tempo", "type")
        w.run_subtype = canon
    mark_reviewed(session, w)
    _touch(session, user_id, w)
    return _record(w)


def _v2_checkin_set(session, user_id, payload, created_at):
    day_raw = payload.get("date")
    try:
        day = date.fromisoformat(str(day_raw)[:10]) if day_raw else today_bangkok()
    except ValueError:
        raise _Rejected("invalid date", "date")
    kwargs: dict[str, Any] = {}
    for field, cast, key in (("weight_kg", float, "weight_kg"), ("feet", int, "feet"), ("steps", int, "steps")):
        val = payload.get(field, payload.get("kg") if field == "weight_kg" else None)
        if val is None:
            continue
        try:
            kwargs[key] = cast(val)
        except (TypeError, ValueError):
            raise _Rejected(f"invalid {field}", field)
    if not kwargs:
        raise _Rejected("nothing to set", "weight_kg")
    if "feet" in kwargs and not (0 <= kwargs["feet"] <= 3):
        raise _Rejected("feet must be 0-3", "feet")
    if "steps" in kwargs and kwargs["steps"] < 0:
        raise _Rejected("steps must be >= 0", "steps")
    if "weight_kg" in kwargs and kwargs["weight_kg"] <= 0:
        raise _Rejected("weight_kg must be > 0", "weight_kg")
    out = patch_body_log(session, user_id, day, **kwargs)
    bump_data_version(session, user_id)
    return {"date": day.isoformat(), **kwargs, "version": (out or {}).get("date")}


def _v2_strength_log(session, user_id, payload, created_at, base_version):
    workout, err = _resolve_workout(session, user_id, payload)
    if err or workout is None:
        raise _Rejected(err or "workout not found", "workout_id")
    if _desktop_edited_after(session, workout, base_version):
        raise _Conflict(workout)
    try:
        res = _apply_session_log(session, user_id, payload)
    except ValueError as exc:
        raise _Rejected(str(exc), "exercises")
    res["version"] = res.get("version_id")
    return res


def _v2_swap(session, user_id, payload, created_at):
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


def _v2_keep_draft(session, user_id, payload, created_at):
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


def _v2_discard_draft(session, user_id, payload, created_at):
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


_V2_HANDLERS = {
    "review.set_type": _v2_review_set_type,
    "review.set_rpe": _v2_review_set_rpe,
    "review.note": _v2_review_note,
    "review.confirm_suggested": _v2_review_confirm,
    "checkin.set": _v2_checkin_set,
    "gym.swap_recorded": _v2_swap,
    "planned.keep_draft": _v2_keep_draft,
    "planned.discard_draft": _v2_discard_draft,
}


def _apply_v2(session: Session, user_id, op_type: str, mid, payload, created_at, base_version) -> dict[str, Any]:
    """Run one v2 kind; the stored ledger result is the full ok/conflict/rejected record."""
    base = {"client_mutation_id": str(mid), "kind": op_type, "op_type": op_type}

    def _run():
        if op_type == "strength.log_session":
            rec = _v2_strength_log(session, user_id, payload, created_at, base_version)
        else:
            rec = _V2_HANDLERS[op_type](session, user_id, payload, created_at)
        return {"status": "ok", "record": rec, "version": rec.get("version")}

    try:
        stored = apply_once(session, user_id, mid, op_type, _run)
    except _Conflict as c:
        return {
            **base,
            "status": "conflict",
            "reason": "edited_elsewhere",
            "choices": ["keep_mine", "keep_server"],
            "server_version": _server_version(session, c.workout),
        }
    except _Rejected as r:
        return {**base, "status": "rejected", "error": r.error, "field": r.field}
    except ValueError as exc:
        return {**base, "status": "rejected", "error": str(exc), "field": None}
    try:
        from backend.services import home_cache

        home_cache.invalidate(user_id)
    except Exception:
        pass
    return {**base, **(stored or {})}


def apply_op(session: Session, user_id, op: dict[str, Any]) -> dict[str, Any]:
    op_type = str(op.get("op_type") or op.get("kind") or "")
    mid = op.get("client_mutation_id")
    if not mid:
        return {"status": "rejected" if op_type in V2_KINDS else "invalid", "error": "client_mutation_id is required", "op_type": op_type, "kind": op_type, "field": "client_mutation_id"}
    if op_type not in SUPPORTED_OPS:
        return {"status": "invalid", "error": f"unsupported op_type {op_type}", "client_mutation_id": str(mid), "op_type": op_type, "kind": op_type, "field": "kind"}
    payload = op.get("payload") or {}
    created_at = _parse_dt(op.get("created_at"))
    base_version = op.get("base_version")
    if _as_uuid(mid) is None:
        return {"status": "rejected", "error": "client_mutation_id must be a uuid", "client_mutation_id": str(mid), "op_type": op_type, "kind": op_type, "field": "client_mutation_id"}
    if op_type in V2_KINDS:
        return _apply_v2(session, user_id, op_type, mid, payload, created_at, base_version)

    def _run():
        if op_type == "session_log":
            workout, err = _resolve_workout(session, user_id, payload)
            if err:
                raise ValueError(err)
            if workout is not None and _desktop_edited_after(session, workout, base_version):
                raise _Conflict(workout)
            return _apply_session_log(session, user_id, payload)
        if op_type == "session_meta":
            return _apply_session_meta(session, user_id, payload, created_at)
        if op_type == "move_session":
            return _apply_move_session(session, user_id, payload)
        if op_type == "review_session":
            return _apply_review_session(session, user_id, payload, created_at)
        return _apply_weigh_in(session, user_id, payload)

    try:
        result = apply_once(session, user_id, mid, op_type, _run)
    except _Conflict as conflict:
        return {
            "status": "conflict",
            "client_mutation_id": str(mid),
            "op_type": op_type,
            "server_version": _server_version(session, conflict.workout),
        }
    except ValueError as exc:
        return {
            "status": "invalid",
            "client_mutation_id": str(mid),
            "op_type": op_type,
            "error": str(exc),
        }
    if result is None:
        return {"status": "duplicate", "client_mutation_id": str(mid), "op_type": op_type}
    # apply_once returns the stored dict; a second call is a duplicate when we
    # already had a row. Callers distinguish via the `seen` flag below.
    return {
        "status": "applied",
        "client_mutation_id": str(mid),
        "op_type": op_type,
        "result": result,
    }


class _Conflict(Exception):
    def __init__(self, workout: Workout):
        super().__init__("conflict")
        self.workout = workout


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
