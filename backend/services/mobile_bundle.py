"""GET /api/mobile/bundle v2 — one payload the phone caches (PWA, sprint O, #2235).

No second logic: every section is assembled from the owner function the web uses.
This module selects, batches and serialises. It computes no TSS, load, pace, race
estimate or plan match.

    home         build_home_v4 (revamp_home)
    what_now     build_what_now (revamp_home): primary action + up to 2 then items
    week         week_payload for this week and next (week_view)
    log          build_training_log, last 21 days (training_log; same query as /api/training-log)
    review       review_queue (review_queue)
    session_detail  cached drawer summary per logged session (strength_detail, plan_vs_done)
    race_day     race_plan_panel + estimate_race_finish (revamp_home)
    gym          planned strength, templates, library, swaps, last numbers
    checkin      body_log_store
    sync         sync_provider_status
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from backend.models import (
    PlanExercise,
    PlannedSession,
    Race,
    Workout,
    WorkoutExercise,
    WorkoutSplit,
    WorkoutTemplate,
)
from backend.services.axis_strength import fetch_trend_mass, get_anchor_lifts, get_strength
from backend.services.review_queue import review_queue
from backend.services.lap_rows import lap_rows
from backend.services.workout_merge import clean_avg_hr, clean_hr
from backend.services.week_view import week_view
from backend.utils.time import today_bangkok

_log = logging.getLogger(__name__)

LIBRARY_CAP = 180
LOG_DAYS = 21
GYM_DAYS = 14
_NOT_IN_ETAG = ("server_time", "as_of")
_ROW_KEYS = (
    "id", "date", "type", "run_subtype", "title", "display_name", "race_id", "type_label", "kind_label", "detail_label", "type_state",
    "tss", "distance_km", "duration_seconds", "average_pace_seconds_per_km", "avg_hr", "plan_match",
    "notes", "source", "exercise_count", "sets_summary", "row_kind", "planned_id", "planned_status",
    "skip_label", "start_time", "session_effort",
)


def _iso(d) -> Optional[str]:
    if d is None:
        return None
    if hasattr(d, "isoformat"):
        return d.isoformat()
    return str(d)


def _json_ready(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    return value


def bundle_etag(payload: dict[str, Any]) -> str:
    stable = {k: v for k, v in payload.items() if k not in _NOT_IN_ETAG}
    blob = json.dumps(stable, sort_keys=True, default=str, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


# Bumped by the write middleware (home_cache.invalidate). Not the payload clock.
_timings: contextvars.ContextVar = contextvars.ContextVar("mobile_bundle_timings", default=None)
_LIBRARY_TTL = 300.0
_library_cache: dict[str, Any] = {"at": 0.0, "rows": None}


def bundle_etag_cheap(session: Session, user_id, today: date, days: int) -> str:
    """Identity of the bundle without building it. A weigh-in, review, or sync changes it."""
    from backend.services import home_cache
    from backend.services.data_version import get_data_version

    uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    raw = "|".join((
        "2",
        str(max(1, min(14, int(days)))),
        today.isoformat(),
        str(get_data_version(session, uid)),
        str(home_cache._gen(uid)),
    ))
    return hashlib.sha256(raw.encode()).hexdigest()


def server_timing() -> str:
    timings = _timings.get() or {}
    return ", ".join(f"{name};dur={ms}" for name, ms in timings.items())


def _cached(session: Session, uid, today: date, key: str, compute: Callable[[], Any]) -> Any:
    """Section snapshot. SQLite (tests) stays in-process so each engine keeps its own rows."""
    from backend.services import home_cache

    day = today.isoformat()

    def ready():
        return _json_ready(compute())

    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        return home_cache.get_or_compute(uid, f"{key}|{day}|{id(bind)}", ready)
    try:
        data, _age = home_cache.get_swr(
            uid, day, ready, key=key, background=False, write_async=True,
        )
        return data
    except Exception:
        _log.exception("mobile section cache failed key=%s", key)
        return ready()


def _exercises_from_structure(structure) -> list[dict[str, Any]]:
    from backend.services.session_exercises import enrich_generated_exercises

    if not isinstance(structure, dict):
        return []
    raw = structure.get("exercises") or []
    if not isinstance(raw, list):
        return []
    out = [dict(ex) for ex in raw if isinstance(ex, dict)]
    if out and not any(e.get("section_format") for e in out):
        out = enrich_generated_exercises(out)
    return out


# ── sections ────────────────────────────────────────────────────────────────

_HOME_KEYS = ("header", "kpis", "your_days", "next_race", "checkin", "errors")


def _home(session: Session, uid, today: date, queue: Optional[list]) -> dict[str, Any]:
    from backend.services.revamp_home import cached_home_v4

    # The phone reads the fast half (kpis, your days, next race, check-in). Same
    # snapshot the web's /api/home/revamp?part=fast already keeps warm.
    full, _age = cached_home_v4(uid, today, "fast", session=session)
    out = {k: full[k] for k in _HOME_KEYS if k in full}
    out["review_count"] = len(queue or [])
    return out


def _what_now(session: Session, uid, today: date, home: dict[str, Any], queue: list, checkin: dict[str, Any],
              nxt: Optional[dict[str, Any]]) -> dict[str, Any]:
    from backend.services.revamp_home import build_what_now

    groups = (home.get("your_days") or {}).get("groups") or []
    today_group = next((g for g in groups if g.get("kind") == "today"), None)
    day = (checkin or {}).get("today") or {}
    out = build_what_now(session, uid, today, review=queue,
                         checked_in=day.get("weight_kg") is not None or day.get("feet") is not None,
                         next_session=nxt)
    out["today"] = today_group
    return out


def _week(session: Session, uid, today: date) -> dict[str, Any]:
    from backend.services.week_view import week_bounds, week_payload

    ws = week_bounds(today)[0]
    starts = (ws, ws + timedelta(days=7))

    def one(db, start):
        return week_payload(uid, start, session=db, today=today)

    # next_session_for walks the same two weeks again. The view already carries `next`.
    if session.get_bind().dialect.name == "sqlite":
        blocks = [one(session, start) for start in starts]
    else:
        from concurrent.futures import ThreadPoolExecutor

        from backend.db import engine as db_engine

        def run(start):
            with Session(db_engine) as db:
                return one(db, start)

        with ThreadPoolExecutor(max_workers=2) as pool:
            blocks = [f.result() for f in (pool.submit(run, start) for start in starts)]
    nxt = None
    for block in blocks:
        found = ((block or {}).get("view") or {}).get("next")
        if found:
            nxt = found
            break
    return {"this_week": blocks[0], "next_week": blocks[1], "next": nxt}


def _log_section(session: Session, uid, today: date) -> dict[str, Any]:
    from backend.services.training_log import build_training_log

    res = build_training_log(
        session, uid, today - timedelta(days=LOG_DAYS - 1), today, today, include_plan=True,
    )
    weeks = []
    for wk in res["weeks"]:
        rows = [{k: e[k] for k in _ROW_KEYS if k in e} for e in wk["entries"] if e.get("type") != "rest"]
        for r in rows:
            r["avg_hr"] = clean_avg_hr(r.get("avg_hr"))  # not believable -> None; the phone shows a dash
        weeks.append({"week_start": wk["week_start"], "week_end": wk["week_end"], "label": wk["label"],
                      "summary": wk["summary"], "skipped_count": wk["skipped_count"], "entries": rows})
    return {"days": LOG_DAYS, "weeks": weeks}


def _session_detail(session: Session, uid, log: dict[str, Any]) -> dict[str, Any]:
    """Cached drawer summary per logged session. No streams, no route. Batched queries."""
    from backend.services import plan_vs_done as pvd
    from backend.services.strength_detail import build_detail, prior_for_workouts
    from backend.services.strength_tss import canonical_from_workout_exercises
    from backend.utils.workout_types import is_strength_workout

    rows = [e for wk in log["weeks"] for e in wk["entries"] if not e.get("row_kind")]
    wids = [uuid.UUID(e["id"]) for e in rows]
    if not wids:
        return {}
    workouts = {w.id: w for w in session.query(Workout).filter(Workout.id.in_(wids), Workout.user_id == uid).all()}
    exs: dict = {}
    for ex in (session.query(WorkoutExercise).filter(WorkoutExercise.workout_id.in_(wids))
               .order_by(WorkoutExercise.workout_id, WorkoutExercise.display_order)):
        exs.setdefault(ex.workout_id, []).append(ex)
    splits: dict = {}
    for sp in session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(wids)).order_by(WorkoutSplit.split_index):
        splits.setdefault(sp.workout_id, []).append(sp)
    planned = {
        p.matched_workout_id: p
        for p in session.query(PlannedSession).filter(
            PlannedSession.status != "draft", PlannedSession.user_id == uid,
            PlannedSession.matched_workout_id.in_(wids),
        )
    }
    canon_by: dict = {}
    for wid, w in workouts.items():
        if is_strength_workout(w.workout_type) and (exs.get(wid) or getattr(w, "exercises_json", None)):
            canon_by[wid] = getattr(w, "exercises_json", None) or canonical_from_workout_exercises(exs[wid])
    names_by = {wid: [str(c.get("name") if isinstance(c, dict) else getattr(c, "name", "")) for c in canon]
                for wid, canon in canon_by.items()}
    prior = prior_for_workouts(session, uid, [workouts[i] for i in canon_by], names_by) if canon_by else {}

    out: dict[str, Any] = {}
    for e in rows:
        wid = uuid.UUID(e["id"])
        w = workouts.get(wid)
        if w is None:
            continue
        ps = planned.get(wid)
        sp = splits.get(wid) or []
        entry: dict[str, Any] = {
            "tiles": {"duration_seconds": w.duration_seconds, "distance_km": e.get("distance_km"),
                      "tss": e.get("tss"), "avg_hr": clean_avg_hr(w.avg_hr), "pace_seconds_per_km": e.get("average_pace_seconds_per_km")},
            "pills": {"type_label": e.get("type_label"), "kind_label": e.get("kind_label"), "detail_label": e.get("detail_label"), "type_state": e.get("type_state"), "source": e.get("source")},
            "plan_match": e.get("plan_match"),
            "laps": lap_rows(sp),
            "run_sections": pvd.run_drawer_sections(ps, sp) if (ps is not None and sp) else [],
        }
        if wid in canon_by:
            entry["strength_detail"] = build_detail(session, w, canon_by[wid], [], prior=prior.get(wid, {}))
        out[e["id"]] = entry
    return out


def _race_day(session: Session, uid, today: date, home: dict[str, Any]) -> Optional[dict[str, Any]]:
    from backend.services import pacing_plan
    from backend.services.race_finish_estimate import estimate_race_finish
    from backend.services.revamp_home import race_plan_panel

    nr = home.get("next_race") or {}
    if not nr.get("available") or not nr.get("id"):
        return None
    race = session.get(Race, uuid.UUID(nr["id"]))
    if race is None:
        return None
    return {
        "race": {k: nr.get(k) for k in ("id", "name", "race_date", "date_long", "priority", "distance_km",
                                         "distance_label", "start_time", "days_to_race", "goal_label")},
        "pacing_plan": race.pacing_plan,
        "pacing_plan_label": pacing_plan.label(race.pacing_plan),
        "plan": race_plan_panel(session, uid, race, today),
        "estimate": estimate_race_finish(uid, race, today=today, db=session),
        "checklist": nr.get("checklist") or [],
    }


def _planned_v2(p: PlannedSession) -> Optional[dict[str, Any]]:
    from backend.services import session_schema as ss


    if isinstance(p.session_v2, dict) and p.session_v2.get("sections"):
        return p.session_v2
    if p.structure:
        try:
            return ss.convert_legacy(p.structure, kind="strength")
        except Exception:
            return None
    return None


def _library(session: Session) -> list[dict[str, Any]]:
    bind = session.get_bind()
    sqlite = bind is not None and bind.dialect.name == "sqlite"
    now = time.monotonic()
    if not sqlite and _library_cache["rows"] is not None and now - _library_cache["at"] < _LIBRARY_TTL:
        return _library_cache["rows"]
    rows = (session.query(PlanExercise).filter(PlanExercise.active.is_(True))
            .order_by(PlanExercise.name.asc()).limit(LIBRARY_CAP).all())
    out = []
    for r in rows:
        muscles = r.body_parts if isinstance(r.body_parts, list) else []
        if muscles and isinstance(muscles[0], dict):
            muscles = [m.get("part") or m.get("name") for m in muscles if isinstance(m, dict)]
        out.append({
            "id": str(r.id), "name": r.name, "muscles": muscles,
            "groups": r.groups if isinstance(r.groups, list) else [],
            "equipment": r.groups if isinstance(r.groups, list) else [],
            "defaults": {"sets": r.default_sets, "reps": r.default_reps, "load": r.default_load},
            "aliases": [],
        })
    if not sqlite:
        _library_cache["at"] = now
        _library_cache["rows"] = out
    return out


def _swap_history(session: Session, uid) -> dict[str, Any]:
    from backend.services.session_template_overrides import list_overrides

    out: dict[str, Any] = {}
    for r in list_overrides(session, uid):
        name = (r.override or {}).get("replacement")
        if name:
            out[r.exercise_key] = {"usual": name, "replacement": name, "count": 1}
    return out


def _gym(session: Session, uid, today: date) -> dict[str, Any]:
    from backend.services.plan_match_payload import planned_tss_estimates
    from backend.services.strength_detail import last_numbers_for

    end = today + timedelta(days=GYM_DAYS - 1)
    planned = (
        session.query(PlannedSession)
        .filter(PlannedSession.status != "draft", PlannedSession.user_id == uid,
                PlannedSession.planned_date >= today, PlannedSession.planned_date <= end)
        .order_by(PlannedSession.planned_date.asc()).all()
    )
    strength = [p for p in planned if (p.session_type or "").lower() in ("strength", "plyo", "mobility")]
    est = planned_tss_estimates(session, strength)
    sessions, names = [], set()
    for p in strength:
        v2 = _planned_v2(p)
        for sec in (v2 or {}).get("sections") or []:
            for ex in (sec or {}).get("exercises") or []:
                if isinstance(ex, dict) and ex.get("name"):
                    names.add(ex["name"])
        sessions.append({"id": str(p.id), "date": _iso(p.planned_date), "name": p.name,
                         "session_type": p.session_type, "status": p.status, "session_v2": v2,
                         "estimated_tss": est.get(str(p.id))})
    templates = [
        {"id": str(t.id), "name": t.name, "session_type": t.session_type, "session_v2": t.session_v2,
         "tss_estimate": t.tss_estimate, "last_used_at": _iso(t.last_used_at)}
        for t in session.query(WorkoutTemplate).filter(WorkoutTemplate.user_id == uid)
        .order_by(WorkoutTemplate.name).all()
    ]
    for t in templates:
        for sec in ((t["session_v2"] or {}).get("sections") or []):
            for ex in (sec or {}).get("exercises") or []:
                if isinstance(ex, dict) and ex.get("name"):
                    names.add(ex["name"])
    from backend.services.plates import gym_extras

    library = _library(session)
    return {
        "sessions": sessions,
        "templates": templates,
        "library": library,
        "swap_history": _swap_history(session, uid),
        "last_numbers": last_numbers_for(session, uid, sorted(names), as_of=today),
        **gym_extras(names | {r["name"] for r in library}),
    }


def _checkin(session: Session, uid, today: date) -> dict[str, Any]:
    from backend.services.body_log_store import body_log_day_payload, body_log_recent_days

    return {"today": body_log_day_payload(session, uid, today), "days": body_log_recent_days(session, uid, today, 7)}


from backend.services.weight_numbers import weight_numbers


def _body(session: Session, uid, today: date, checkin: dict[str, Any]) -> dict[str, Any]:
    """Weight facts for the Body card: owners only (axis_strength trend, body_log stats)."""
    trend, _days = fetch_trend_mass(session, uid, today)
    days = [d for d in checkin["days"] if d.get("weight_kg") is not None]
    return {
        "trend_kg": round(float(trend), 2) if trend is not None else None,
        "numbers": weight_numbers(session, uid, today),
        "last_weigh_in": {"date": days[0]["date"], "kg": days[0]["weight_kg"]} if days else None,
        "weigh_ins": [{"date": d["date"], "kg": d["weight_kg"]} for d in reversed(days)],
        "stats": checkin["today"].get("stats"),
        "weeks8": _weight_weeks8(session, uid, today),
    }


def _weight_weeks8(session: Session, uid, today: date) -> list[dict[str, Any]]:
    """Eight weeks of weigh-ins with the server's own trend value on each (the phone only draws them)."""
    from backend.services.weight_ewma import DEFAULT_SPAN, compute_ewma
    from backend.services.body_log_store import _weight_rows

    rows = sorted(_weight_rows(session, uid, today - timedelta(days=56 + 28), today), key=lambda r: r[0])
    if not rows:
        return []
    ew = compute_ewma([{"date": d, "weight_kg": w} for d, w in rows], span=DEFAULT_SPAN)
    start = today - timedelta(days=55)
    return [{"date": d.isoformat(), "kg": round(w, 2), "trend_kg": round(float(t), 2)}
            for (d, w), t in zip(rows, ew) if d >= start]


def _sync(session: Session, uid) -> dict[str, Any]:
    from backend.services.sync_provider_status import annotate_provider, build_providers

    # #2375: every provider carries sync_word_state / sync_word, the same words as Home, Training and Settings.
    return {k: annotate_provider(v) if isinstance(v, dict) else v for k, v in build_providers(session, uid).items()}


def _guard(name: str, fn: Callable[[], Any], default: Any, session: Optional[Session] = None) -> tuple[Any, float]:
    t0 = time.perf_counter()
    try:
        return fn(), round((time.perf_counter() - t0) * 1000, 1)
    except Exception:
        _log.exception("mobile_bundle section=%s failed", name)
        if session is not None:
            session.rollback()
        return default, round((time.perf_counter() - t0) * 1000, 1)


def _run_sections(session: Session, jobs: list[tuple[str, Callable, Any]], timings: dict[str, float]) -> dict[str, Any]:
    """Independent sections. Postgres runs them together (one session each); SQLite stays on ``session``."""
    if session.get_bind().dialect.name == "sqlite" or len(jobs) < 2:
        out = {}
        for name, fn, default in jobs:
            val, ms = _guard(name, lambda fn=fn: fn(session), default, session)
            timings[name] = ms
            out[name] = val
        return out
    from concurrent.futures import ThreadPoolExecutor

    from backend.db import engine as db_engine

    def one(name: str, fn: Callable, default: Any):
        with Session(db_engine) as db:
            return _guard(name, lambda: fn(db), default, db)

    out: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futs = [(name, pool.submit(one, name, fn, default)) for name, fn, default in jobs]
        for name, fut in futs:
            val, ms = fut.result()
            timings[name] = ms
            out[name] = val
    return out


def build_bundle(
    session: Session,
    user_id,
    *,
    days: int = 7,
    today: Optional[date] = None,
) -> dict[str, Any]:
    from backend.services.data_version import get_data_version

    today = today or today_bangkok()
    days = max(1, min(14, int(days)))
    uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    t: dict[str, float] = {}
    slow = _run_sections(session, [
        ("review", lambda db: review_queue(db, uid, today), []),
        ("home", lambda db: _home(db, uid, today, None), {}),
        ("log", lambda db: _cached(db, uid, today, "derived:mobile:log", lambda: _log_section(db, uid, today)),
         {"days": LOG_DAYS, "weeks": []}),
        ("gym", lambda db: _gym(db, uid, today), {}),
        ("checkin", lambda db: _checkin(db, uid, today), {"today": {}, "days": []}),
        ("week", lambda db: _cached(db, uid, today, "derived:mobile:week", lambda: _week(db, uid, today)), {}),
        ("anchors", lambda db: get_anchor_lifts(db, uid), []),
        ("sync", lambda db: _cached(db, uid, today, "derived:mobile:sync", lambda: _sync(db, uid)), {}),
    ], t)
    queue = slow["review"] or []
    home = slow["home"] or {}
    log = slow["log"] or {"days": LOG_DAYS, "weeks": []}
    gym = slow["gym"] or {}
    checkin = slow["checkin"] or {"today": {}, "days": []}
    week = slow["week"] or {}
    if isinstance(home, dict):
        home["review_count"] = len(queue)
    wn, t["what_now"] = _guard(
        "what_now",
        lambda: _what_now(session, uid, today, home, queue, checkin, (week or {}).get("next")),
        {}, session,
    )
    detail, t["session_detail"] = _guard("session_detail", lambda: _session_detail(session, uid, log), {}, session)
    race, t["race_day"] = _guard("race_day", lambda: _race_day(session, uid, today, home), None, session)
    body, t["body"] = _guard("body", lambda: _body(session, uid, today, checkin), {}, session)
    payload = {
        "today": {"date": today.isoformat()},
        "home": home,
        "what_now": wn,
        "week": week,
        "log": log,
        "review": {"count": len(queue)},
        "review_queue": queue,
        "session_detail": detail,
        "race_day": race,
        "gym": gym,
        # Legacy keys the installed phone screens still read; same objects as the owners above.
        "sessions": [{"id": s["id"], "date": s["date"], "name": s["name"], "session_type": s["session_type"],
                      "status": s["status"], "estimated_tss": s["estimated_tss"], "session_v2": s["session_v2"]}
                     for s in gym.get("sessions", [])],
        "last_numbers": gym.get("last_numbers", {}),
        "library": gym.get("library", []),
        "swap_history": gym.get("swap_history", {}),
        "anchors": slow["anchors"] or [],
        "recent_runs": [  # selection of Log rows; the phone's Last-run card reads these
            {"id": e["id"], "name": e.get("display_name") or e.get("title"), "date": e["date"],
             "duration_seconds": e.get("duration_seconds"), "distance_km": e.get("distance_km"),
             "pace_sec_per_km": e.get("average_pace_seconds_per_km"), "tss": e.get("tss")}
            for e in [r for wk in log.get("weeks", []) for r in wk["entries"]
                      if (r.get("type") or "").lower() in ("run", "running", "race") and not r.get("row_kind")][:3]
        ],
        "checkin": checkin,
        "body": body,
        "sync": slow["sync"] or {},
        "bundle_version": 2,
        "data_version": get_data_version(session, uid),
        "days": days,
    }
    now = datetime.now(timezone.utc).isoformat()
    payload["server_time"] = now
    payload["as_of"] = {k: now for k in payload if k not in ("server_time", "as_of", "bundle_version", "days")}
    _timings.set(dict(t))
    _log.info("mobile_bundle timings_ms=%s", json.dumps(t, sort_keys=True))
    return _json_ready(payload)


def serve_bundle(session: Session, user_id, *, days: int = 7, today: Optional[date] = None) -> dict[str, Any]:
    """Whole-bundle snapshot. A repeat call after a write-miss is this row, not a rebuild."""
    today = today or today_bangkok()
    days = max(1, min(14, int(days)))
    uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    built = {"n": 0}

    def compute():
        built["n"] += 1
        return build_bundle(session, uid, days=days, today=today)

    t0 = time.perf_counter()
    payload = _cached(session, uid, today, f"derived:mobile_bundle:{days}", compute)
    if not built["n"]:
        _timings.set({"bundle_cache": round((time.perf_counter() - t0) * 1000, 1)})
    now = datetime.now(timezone.utc).isoformat()
    payload = dict(payload)
    payload["server_time"] = now
    payload["as_of"] = {k: now for k in payload if k not in ("server_time", "as_of", "bundle_version", "days")}
    return payload


def numbers_for_parity(session: Session, user_id, today: date) -> dict[str, Any]:
    """Subset of bundle numbers compared against existing readers in tests."""
    uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    trend, _ = fetch_trend_mass(session, uid, today)
    from backend.services.weekly_rollup import normalize_week_start

    roll = week_view(session, uid, normalize_week_start(today), today=today)
    strength = get_strength(session, uid, today)
    return {
        "trend_kg": round(float(trend), 2) if trend is not None else None,
        "week_tss": roll.get("tss_total"),
        "strength_score": (strength or {}).get("score"),
    }
