"""#2354: find runs saved twice (Strava + Stryd), merge them reversibly, rebuild what reads them.

Rule (shared by the Settings review list and reconcile.py so new syncs agree with it):
two runs of one user on one day, from different sources, are
  * LIKELY    when duration AND distance are both within 10 % of each other;
  * POSSIBLE  when they overlap in time, or duration/distance are 10-30 % apart
              (and neither is more than 30 % apart).
Nothing is merged without the user. A merge hides the second run (``hidden_at``), it never
deletes it, so Undo restores the exact original rows and totals.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.models import Workout, WorkoutDedupeDecision, WorkoutMerge

_log = logging.getLogger(__name__)

LIKELY_PCT = 0.10
POSSIBLE_PCT = 0.30
_RUN_TYPES = ("run", "running", "race")

# Columns copied from the second run onto the kept run when the kept run has none.
_FILL_FIELDS = (
    "distance_km", "duration_seconds", "elapsed_time_seconds", "avg_hr", "max_hr", "elevation_m",
    "start_time", "strava_activity_url", "strava_activity_pk", "stryd_activity_pk",
    "avg_power", "max_power", "np", "avg_cadence_spm", "avg_stride_m", "session_effort",
    "feeling", "run_subtype", "shoe_id", "temperature_c", "humidity_pct", "zone2_minutes",
    "easy_minutes", "reviewed_at", "execution", "session_v2", "speed_signal", "endurance_signal",
    "decoupling_percent", "flat_equivalent_pace",
)
_TSS_FIELDS = ("tss", "tss_power", "tss_stryd", "tss_source", "tss_method")

# Child rows that follow the run. (table, column, "one" = only moved when the kept run has none.)
_CHILDREN = (
    ("workout_splits", "workout_id", "one"),
    ("workout_exercises", "workout_id", "one"),
    ("run_form_metrics", "workout_id", "one"),
    ("workout_feel", "workout_id", "one"),
    ("session_versions", "workout_id", "all"),
    ("planned_sessions", "matched_workout_id", "all"),
    ("races", "workout_id", "all"),
    ("races", "addon_workout_id", "all"),
    ("race_checkpoints", "met_workout_id", "all"),
    ("decisions", "session_id", "all"),
)


def sources_of(w) -> set[str]:
    out = set()
    from backend.services.source_registry import SOURCES
    for key, src in SOURCES.items():
        if src.legacy_pk_column and getattr(w, src.legacy_pk_column, None):
            out.add(key)
    if not out and w.source:
        from backend.services.source_registry import parse_source
        out |= parse_source(w.source)
    return out


def _gap(a, b) -> Optional[float]:
    """Relative difference (0..1) between two positive numbers; None when one is missing."""
    if a is None or b is None:
        return None
    a, b = float(a), float(b)
    if a <= 0 or b <= 0:
        return None
    return abs(a - b) / max(a, b)


def _span(w):
    if w.start_time is None or not w.duration_seconds:
        return None
    return w.start_time, w.start_time + timedelta(seconds=int(w.duration_seconds))


def classify_pair(a, b) -> Optional[str]:
    """'likely' | 'possible' | None for two workouts of the same user."""
    if a.id == b.id or a.workout_date != b.workout_date:
        return None
    sa, sb = sources_of(a), sources_of(b)
    if not sa or not sb or (sa & sb):
        return None
    dur, dist = _gap(a.duration_seconds, b.duration_seconds), _gap(a.distance_km, b.distance_km)
    if dur is not None and dist is not None:
        if dur <= LIKELY_PCT and dist <= LIKELY_PCT:
            return "likely"
        if dur <= POSSIBLE_PCT and dist <= POSSIBLE_PCT:
            return "possible"
        return None
    # A metric is missing on one side: only a time overlap makes it worth showing.
    xa, xb = _span(a), _span(b)
    if xa and xb and xa[0] < xb[1] and xb[0] < xa[1]:
        return "possible"
    return None


def activity_matches_workout(act_start, act_distance_km, act_duration_s, w) -> bool:
    """reconcile.py rule for a new source activity vs an existing single-source workout (LIKELY only)."""
    if act_start is None or w.workout_date is None:
        return False
    dur, dist = _gap(act_duration_s, w.duration_seconds), _gap(act_distance_km, w.distance_km)
    return dur is not None and dist is not None and dur <= LIKELY_PCT and dist <= LIKELY_PCT


def pair_key(a_id, b_id) -> tuple[uuid.UUID, uuid.UUID]:
    a, b = uuid.UUID(str(a_id)), uuid.UUID(str(b_id))
    return (a, b) if str(a) < str(b) else (b, a)


def _brief(w) -> dict[str, Any]:
    return {
        "id": str(w.id), "name": w.name, "workout_date": str(w.workout_date),
        "start_time": w.start_time.isoformat() if w.start_time else None,
        "distance_km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_seconds": w.duration_seconds, "avg_hr": w.avg_hr,
        "tss": float(w.tss) if w.tss is not None else None,
        "sources": sorted(sources_of(w)),
    }


def find_duplicates(session: Session, user_id) -> dict[str, list[dict]]:
    uid = uuid.UUID(str(user_id))
    runs = (
        session.query(Workout)
        .filter(Workout.user_id == uid, Workout.workout_type.in_(_RUN_TYPES))
        .order_by(Workout.workout_date, Workout.start_time)
        .all()
    )
    decided = {
        (d.workout_a_id, d.workout_b_id)
        for d in session.query(WorkoutDedupeDecision).filter(WorkoutDedupeDecision.user_id == uid)
    }
    by_day: dict[date, list] = {}
    for w in runs:
        by_day.setdefault(w.workout_date, []).append(w)
    out: dict[str, list[dict]] = {"likely": [], "possible": []}
    for day, ws in by_day.items():
        for i, a in enumerate(ws):
            for b in ws[i + 1:]:
                kind = classify_pair(a, b)
                if kind is None or pair_key(a.id, b.id) in decided:
                    continue
                out[kind].append({"kind": kind, "date": str(day), "a": _brief(a), "b": _brief(b)})
    return out


def list_merges(session: Session, user_id) -> list[dict]:
    uid = uuid.UUID(str(user_id))
    rows = (
        session.query(WorkoutMerge)
        .filter(WorkoutMerge.user_id == uid, WorkoutMerge.undone_at.is_(None))
        .order_by(WorkoutMerge.merged_at.desc()).limit(20).all()
    )
    out = []
    for m in rows:
        p = session.query(Workout).filter(Workout.id == m.primary_id).first()
        out.append({
            "id": str(m.id), "merged_at": m.merged_at.isoformat(),
            "name": p.name if p else None, "workout_date": str(p.workout_date) if p else None,
        })
    return out


# ── merge / undo ────────────────────────────────────────────────────────────────

def _jsonable(v):
    if isinstance(v, Decimal):
        return {"_t": "dec", "v": str(v)}
    if isinstance(v, datetime):
        return {"_t": "dt", "v": v.isoformat()}
    if isinstance(v, uuid.UUID):
        return {"_t": "uuid", "v": str(v)}
    return v


def _restore(v):
    if isinstance(v, dict) and "_t" in v:
        if v["_t"] == "dec":
            return Decimal(v["v"])
        if v["_t"] == "dt":
            return datetime.fromisoformat(v["v"])
        if v["_t"] == "uuid":
            return uuid.UUID(v["v"])
    return v


def _score(session: Session, w) -> tuple:
    linked = session.execute(
        text("SELECT (SELECT count(*) FROM planned_sessions WHERE matched_workout_id=:w) + "
             "(SELECT count(*) FROM races WHERE workout_id=:w OR addon_workout_id=:w)"), {"w": w.id},
    ).scalar() or 0
    splits = session.execute(text("SELECT count(*) FROM workout_splits WHERE workout_id=:w"), {"w": w.id}).scalar() or 0
    return (int(linked), bool(w.reviewed_at or w.session_effort or w.remarks), int(splits), bool(w.avg_power), -len(w.name or ""))


def merge_workouts(session: Session, user_id, a_id, b_id) -> WorkoutMerge:
    """Merge two runs into one. Caller commits and then calls rebuild_after_change()."""
    uid = uuid.UUID(str(user_id))
    rows = session.query(Workout).filter(Workout.user_id == uid, Workout.id.in_([uuid.UUID(str(a_id)), uuid.UUID(str(b_id))])).all()
    if len(rows) != 2:
        raise LookupError("run not found")
    a, b = rows
    if classify_pair(a, b) is None:
        raise ValueError("these runs are not a duplicate pair")
    keep, drop = (a, b) if _score(session, a) >= _score(session, b) else (b, a)

    before: dict[str, Any] = {}
    for f in (*_FILL_FIELDS, *_TSS_FIELDS, "source", "remarks"):
        before[f] = _jsonable(getattr(keep, f))
    for f in _FILL_FIELDS:
        if getattr(keep, f) is None and getattr(drop, f) is not None:
            setattr(keep, f, getattr(drop, f))
    # Best TSS: power-based beats pace/HR estimates; otherwise keep the kept run's own.
    if keep.tss is None or (drop.tss is not None and drop.tss_source in ("power", "stryd") and keep.tss_source not in ("power", "stryd")):
        for f in _TSS_FIELDS:
            setattr(keep, f, getattr(drop, f))
    from backend.services.source_registry import join_sources
    _both = sources_of(keep) | sources_of(drop)
    keep.source = join_sources(_both - {"manual"}) if len(_both - {"manual"}) > 1 else keep.source
    if drop.remarks and drop.remarks != keep.remarks:
        keep.remarks = f"{keep.remarks}\n{drop.remarks}" if keep.remarks else drop.remarks

    moved: list[dict] = []
    for table, col, mode in _CHILDREN:
        if mode == "one" and session.execute(text(f"SELECT 1 FROM {table} WHERE {col}=:k LIMIT 1"), {"k": keep.id}).first():
            continue
        ids = [str(r[0]) for r in session.execute(
            text(f"UPDATE {table} SET {col}=:k WHERE {col}=:d RETURNING id"), {"k": keep.id, "d": drop.id})]
        if ids:
            moved.append({"table": table, "col": col, "ids": ids})
    if not session.execute(text("SELECT 1 FROM activity_streams WHERE workout_id=:k"), {"k": keep.id}).first():
        if session.execute(text("UPDATE activity_streams SET workout_id=:k WHERE workout_id=:d"), {"k": keep.id, "d": drop.id}).rowcount:
            moved.append({"table": "activity_streams", "col": "workout_id", "ids": None})

    drop.hidden_at = datetime.now(tz=timezone.utc)
    m = WorkoutMerge(
        user_id=uid, primary_id=keep.id, secondary_id=drop.id,
        undo_json={"before": before, "moved": moved, "dates": [str(keep.workout_date)]},
    )
    session.add(m)
    session.flush()
    return m


def undo_merge(session: Session, user_id, merge_id) -> WorkoutMerge:
    uid = uuid.UUID(str(user_id))
    m = session.query(WorkoutMerge).filter(WorkoutMerge.id == uuid.UUID(str(merge_id)), WorkoutMerge.user_id == uid).first()
    if m is None:
        raise LookupError("merge not found")
    if m.undone_at is not None:
        raise ValueError("already undone")
    keep = session.query(Workout).filter(Workout.id == m.primary_id).first()
    drop = session.query(Workout).execution_options(include_hidden=True).filter(Workout.id == m.secondary_id).first()
    for f, v in m.undo_json["before"].items():
        setattr(keep, f, _restore(v))
    for mv in m.undo_json["moved"]:
        t, c = mv["table"], mv["col"]
        if mv["ids"] is None:
            session.execute(text(f"UPDATE {t} SET {c}=:d WHERE {c}=:k"), {"k": keep.id, "d": drop.id})
        else:
            session.execute(text(f"UPDATE {t} SET {c}=:d WHERE id = ANY(CAST(:ids AS uuid[]))"),
                            {"d": drop.id, "ids": mv["ids"]})
    drop.hidden_at = None
    m.undone_at = datetime.now(tz=timezone.utc)
    session.flush()
    return m


def keep_both(session: Session, user_id, a_id, b_id) -> None:
    a, b = pair_key(a_id, b_id)
    session.execute(
        text("INSERT INTO workout_dedupe_decisions (user_id, workout_a_id, workout_b_id, decision) "
             "VALUES (:u,:a,:b,'keep_both') ON CONFLICT ON CONSTRAINT uq_workout_dedupe_pair DO NOTHING"),
        {"u": uuid.UUID(str(user_id)), "a": a, "b": b},
    )


def forget_keep_both(session: Session, user_id, a_id, b_id) -> None:
    a, b = pair_key(a_id, b_id)
    session.execute(text("DELETE FROM workout_dedupe_decisions WHERE user_id=:u AND workout_a_id=:a AND workout_b_id=:b"),
                    {"u": uuid.UUID(str(user_id)), "a": a, "b": b})


# ── rebuild everything that reads the run list ──────────────────────────────────

def rebuild_after_change(user_id) -> dict[str, Any]:
    """Snapshots (whole history), race calibration + predictions + load plan, weekly/Home/Season caches."""
    from backend.db import engine
    from backend.services import home_cache
    from backend.services.training_load import recompute_user_snapshots

    report: dict[str, Any] = {}
    try:
        report["snapshots"] = recompute_user_snapshots(str(user_id))
    except Exception:
        _log.warning("dedupe snapshot rebuild failed for %s", user_id, exc_info=True)
    try:
        from backend.services import race_calibration

        with Session(engine) as s:
            report["calibrations"] = race_calibration.ensure_calibrations(str(user_id), s)
            race_calibration.after_race_write(s, uuid.UUID(str(user_id)))
    except Exception:
        _log.warning("dedupe race rebuild failed for %s", user_id, exc_info=True)
    try:
        # BB-4: records calculated later follow the corrected history; records saved live are left as they were.
        from backend.db import engine
        from backend.services import race_readiness_records
        from backend.utils.time import today_bangkok

        with Session(engine) as s:
            report["race_records"] = race_readiness_records.recalc_later_records(s, uuid.UUID(str(user_id)), today_bangkok())
            s.commit()
    except Exception:
        _log.warning("dedupe race record rebuild failed for %s", user_id, exc_info=True)
    try:
        home_cache.invalidate(uuid.UUID(str(user_id)))
        home_cache.snapshot_drop(uuid.UUID(str(user_id)))
    except Exception:
        _log.warning("dedupe cache drop failed for %s", user_id, exc_info=True)
    return report
