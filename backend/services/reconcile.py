"""Reconcile source activities (Strava, Stryd) into unified workout rows."""
from __future__ import annotations

import logging
import uuid as _uuid
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import and_ as _and, or_ as _or
from sqlalchemy.orm import Session as _Session, defer as _defer, load_only as _load_only, undefer as _undefer

from backend.utils.time import to_bangkok, today_bangkok

_log = logging.getLogger(__name__)


_TOLERANCE = timedelta(minutes=5)


def _build_workout_index(workouts: list) -> dict:
    """Index workouts by date for O(1) date lookup instead of O(n) full scan."""
    index: dict = {}
    for w in workouts:
        if w.start_time is not None:
            index.setdefault(w.start_time.date(), []).append(w)
    return index


def _find_by_linked_pk(source_type: str, act, existing_workouts: list):
    """Match a workout already linked to this source row (second-pass merge)."""
    if source_type == "strava":
        for w in existing_workouts:
            if w.strava_activity_pk == act.id:
                return w
    else:
        for w in existing_workouts:
            if w.stryd_activity_pk == act.id:
                return w
    return None


def _find_stryd_partner_via_strava(
    stryd_act,
    existing_workouts: list,
    strava_by_id: dict,
    tolerance: timedelta,
):
    """Strava-first sync: merge Stryd when start times differ but Strava row aligns."""
    if stryd_act.start_time is None:
        return None
    tol_s = tolerance.total_seconds()
    best = None
    best_delta = None
    for w in existing_workouts:
        if w.strava_activity_pk is None or w.stryd_activity_pk is not None:
            continue
        sa = strava_by_id.get(w.strava_activity_pk)
        if sa is None or sa.start_time is None:
            continue
        delta = abs((sa.start_time - stryd_act.start_time).total_seconds())
        if delta <= tol_s and (best_delta is None or delta < best_delta):
            best = w
            best_delta = delta
    return best


def _find_in_index(start_time, index: dict, tolerance: timedelta):
    """Match a workout using the date-bucketed index.

    Checks same date and adjacent dates so activities near midnight are found
    even when the tolerance window crosses a day boundary.
    """
    if start_time is None:
        return None
    lower = start_time - tolerance
    upper = start_time + tolerance
    candidates = []
    for d in {lower.date(), start_time.date(), upper.date()}:
        candidates.extend(index.get(d, []))
    matches = [w for w in candidates if w.start_time and lower <= w.start_time <= upper]
    if not matches:
        return None
    return min(matches, key=lambda w: abs((w.start_time - start_time).total_seconds()))


def _make_proxy(
    act,
    source_type: str,
    existing_workout=None,
    *,
    strava_by_id: dict | None = None,
    stryd_by_id: dict | None = None,
) -> SimpleNamespace:
    """Build a SimpleNamespace compatible with compute_best_values.

    When reconciling a second source onto an existing workout, attach both
    source activities so field precedence (e.g. Strava distance before Stryd)
    is evaluated correctly in a single pass.
    """
    ow = existing_workout
    strava = act if source_type == "strava" else None
    stryd = act if source_type == "stryd" else None
    if ow is not None:
        if strava is None and getattr(ow, "strava_activity_pk", None) and strava_by_id:
            strava = strava_by_id.get(ow.strava_activity_pk)
        if stryd is None and getattr(ow, "stryd_activity_pk", None) and stryd_by_id:
            stryd = stryd_by_id.get(ow.stryd_activity_pk)
    return SimpleNamespace(
        manual_overrides=getattr(ow, "manual_overrides", None) if ow else None,
        strava_activity=strava,
        stryd_activity=stryd,
        distance_km=float(ow.distance_km) if ow and getattr(ow, "distance_km", None) is not None else None,
        duration_seconds=getattr(ow, "duration_seconds", None) if ow else None,
        avg_hr=getattr(ow, "avg_hr", None) if ow else None,
        avg_power_w=None,
        tss=getattr(ow, "tss", None) if ow else None,
        name=getattr(ow, "name", None) if ow else None,
    )


def _apply_best(workout, best: dict) -> None:
    overrides = workout.manual_overrides or {}
    if "name" not in overrides and best.get("best_name"):
        workout.name = best["best_name"]
    if "distance_km" not in overrides and best.get("best_distance_km") is not None:
        workout.distance_km = best["best_distance_km"]
    if "duration_seconds" not in overrides and best.get("best_duration_seconds") is not None:
        workout.duration_seconds = best["best_duration_seconds"]
    if "avg_hr" not in overrides and best.get("best_avg_hr") is not None:
        from backend.services.workout_merge import clean_hr

        hr = clean_hr(best["best_avg_hr"])
        if hr is not None:
            workout.avg_hr = hr
    # Stryd stress TSS stays on stryd_activities; workout.tss is app-computed via tss.py.


def _apply_stryd_metrics(workout, act) -> None:
    """Copy workout-level Stryd power/cadence/stride aggregates onto the workout."""
    from backend.services.treadmill_ngp import normalize_treadmill_signal

    fm = getattr(act, "form_metrics", None) or {}
    if getattr(act, "avg_power_w", None) is not None:
        workout.avg_power = int(act.avg_power_w)
    if fm.get("max_power_w") is not None:
        workout.max_power = int(fm["max_power_w"])
    if fm.get("np_w") is not None:
        workout.np = int(fm["np_w"])
    if fm.get("cadence_spm") is not None:
        workout.avg_cadence_spm = int(round(fm["cadence_spm"]))
    if fm.get("stride_length_m") is not None:
        workout.avg_stride_m = round(float(fm["stride_length_m"]), 2)

    # Treadmill NGP normalization (issue #1219): single canonical call site.
    grade = getattr(act, "grade_percent", None)
    distance_km = getattr(act, "distance_km", None)
    duration_seconds = getattr(act, "duration_seconds", None)
    if grade is not None and distance_km and duration_seconds:
        pace_s_per_km = float(duration_seconds) / float(distance_km)
        signal = {"pace_seconds_per_km": pace_s_per_km, "grade_percent": float(grade)}
        normalized = normalize_treadmill_signal(signal)
        if "flat_equivalent_pace" in normalized:
            workout.flat_equivalent_pace = round(normalized["flat_equivalent_pace"], 2)


def strava_splits_metric_to_rows(splits_metric) -> list[dict]:
    """Map Strava 1 km ``splits_metric`` blobs into workout_splits field dicts.

    Strava always emits these for GPS runs (distance in metres, times in seconds).
    Empty / malformed input returns ``[]`` — never invent a split.
    """
    if not isinstance(splits_metric, list) or not splits_metric:
        return []
    rows: list[dict] = []
    for i, raw in enumerate(splits_metric, start=1):
        if not isinstance(raw, dict):
            continue
        dist_km = raw.get("distance_km")
        if dist_km is None and raw.get("distance") is not None:
            try:
                dist_km = float(raw["distance"]) / 1000.0
            except (TypeError, ValueError):
                dist_km = 0.0
        try:
            dist_km = float(dist_km or 0)
        except (TypeError, ValueError):
            dist_km = 0.0
        moving = raw.get("moving_time", raw.get("moving_time_seconds"))
        elapsed = raw.get("elapsed_time", raw.get("elapsed_time_seconds"))
        try:
            moving_i = int(moving) if moving is not None else None
        except (TypeError, ValueError):
            moving_i = None
        try:
            elapsed_i = int(elapsed) if elapsed is not None else None
        except (TypeError, ValueError):
            elapsed_i = None
        dur = moving_i or elapsed_i or 0
        hr = raw.get("average_heartrate", raw.get("avg_hr"))
        watts = raw.get("average_watts", raw.get("avg_power"))
        cad = raw.get("average_cadence", raw.get("cadence_spm"))
        cad_i = None
        if cad is not None:
            try:
                cad_f = float(cad)
                cad_i = int(round(cad_f * 2 if cad_f < 100 else cad_f))
            except (TypeError, ValueError):
                cad_i = None
        split_idx = raw.get("split")
        try:
            split_idx = int(split_idx) if split_idx is not None else i
        except (TypeError, ValueError):
            split_idx = i
        rows.append({
            "split_index": split_idx,
            "distance_km": round(dist_km, 3),
            "duration_seconds": dur,
            "moving_time_seconds": moving_i if moving_i is not None else dur,
            "elapsed_time_seconds": elapsed_i if elapsed_i is not None else dur,
            "avg_hr": int(round(float(hr))) if hr not in (None, 0) else None,
            "avg_power": int(round(float(watts))) if watts not in (None, 0) else None,
            "cadence_spm": cad_i,
            "stride_length_m": None,
            "lap_type": "auto",
        })
    return rows


def strava_metric_from_activity(act) -> list:
    """1 km splits: promoted column first, then detail_payload. Never invents rows."""
    if act is None:
        return []
    metric = getattr(act, "splits_metric", None)
    if isinstance(metric, list) and metric:
        return metric
    detail = getattr(act, "detail_payload", None) or {}
    if isinstance(detail, dict):
        metric = detail.get("splits_metric")
        if isinstance(metric, list) and metric:
            return metric
    return []


def apply_strava_detail_fields(sa, detail, streams=None) -> None:
    """Copy a Strava detail/streams fetch onto a StravaActivity instance."""
    if isinstance(detail, dict) and detail:
        sa.detail_payload = detail
        sa.laps = detail.get("laps") or []
        sa.splits_metric = detail.get("splits_metric") or []
        sa.best_efforts = detail.get("best_efforts") or []
        if detail.get("calories") is not None:
            sa.calories = detail.get("calories")
    if isinstance(streams, dict) and streams:
        sa.streams_payload = streams


def fill_strava_km_splits_if_missing(workout_id, strava_act, *, user_id: str) -> list[dict]:
    """Map Strava 1 km splits onto an empty workout; fetch detail once if needed.

    Persists enrichment + workout_splits in a nested session so a GET /full
    does not have to commit the request session. Returns mapped row dicts
    (possibly empty). Network failures log and return [] — never raise.
    """
    if strava_act is None:
        return []
    metric = strava_metric_from_activity(strava_act)
    detail = None
    streams = None
    fetched = False
    already_detailed = (
        getattr(strava_act, "splits_metric", None) is not None
        or getattr(strava_act, "laps", None) is not None
        or (
            isinstance(getattr(strava_act, "detail_payload", None), dict)
            and bool(strava_act.detail_payload)
        )
    )
    if not metric and not already_detailed:
        try:
            from backend.services.strava_sync import _enrich_activity
            detail, streams = _enrich_activity(user_id, strava_act.strava_activity_id)
        except Exception:
            _log.exception("strava detail fetch failed for workout %s", workout_id)
            detail, streams = None, None
        fetched = True
        if isinstance(detail, dict):
            metric = detail.get("splits_metric") or []
            # Mirror onto the request-scoped instance so /full sources.strava
            # can serve laps/splits without a refresh of deferred columns.
            apply_strava_detail_fields(strava_act, detail, streams)
    rows = strava_splits_metric_to_rows(metric)
    if not rows and not fetched and not metric:
        return []
    from backend.db import engine as _engine
    from backend.models import StravaActivity, Workout
    with _Session(_engine) as session:
        act = session.get(StravaActivity, strava_act.id)
        w = session.get(Workout, workout_id)
        if act is not None:
            if fetched:
                apply_strava_detail_fields(act, detail, streams)
            elif act.splits_metric is None:
                blob = getattr(strava_act, "detail_payload", None)
                if isinstance(blob, dict) and blob:
                    apply_strava_detail_fields(act, blob, None)
        if w is not None and rows:
            _write_split_rows(session, w, rows)
        if fetched and streams and w is not None:
            from backend.services.activity_streams import extract_strava_streams
            stream_row, _err = extract_strava_streams(streams)
            if stream_row:
                write_activity_stream(w.id, stream_row, session)
        session.commit()
    return rows


def synthetic_split_rows(workout_id, rows: list[dict]) -> list[SimpleNamespace]:
    """Read-path stand-ins so /full can show Strava 1 km splits before a re-sync."""
    out = []
    for i, row in enumerate(rows, start=1):
        out.append(SimpleNamespace(
            id=None,
            workout_id=workout_id,
            split_index=row.get("split_index") or i,
            distance_km=row.get("distance_km") or 0,
            duration_seconds=row.get("duration_seconds") or 0,
            moving_time_seconds=row.get("moving_time_seconds"),
            elapsed_time_seconds=row.get("elapsed_time_seconds"),
            avg_hr=row.get("avg_hr"),
            avg_power=row.get("avg_power"),
            cadence_spm=row.get("cadence_spm"),
            stride_length_m=row.get("stride_length_m"),
            lap_type=row.get("lap_type") or "auto",
            intensity_band=row.get("intensity_band"),
            created_at=None,
            updated_at=None,
        ))
    return out


def _write_split_rows(session, workout, rows: list[dict]) -> bool:
    """Replace a workout's splits. Returns True if anything was written."""
    from backend.models import WorkoutSplit
    if not rows:
        return False
    session.query(WorkoutSplit).filter(WorkoutSplit.workout_id == workout.id).delete()
    session.flush()
    session.add_all([
        WorkoutSplit(
            workout_id=workout.id,
            split_index=r["split_index"],
            distance_km=r.get("distance_km") or 0,
            duration_seconds=r.get("duration_seconds") or 0,
            moving_time_seconds=r.get("moving_time_seconds") or r.get("duration_seconds") or 0,
            elapsed_time_seconds=r.get("elapsed_time_seconds") or r.get("duration_seconds") or 0,
            avg_hr=r.get("avg_hr"),
            avg_power=r.get("avg_power"),
            cadence_spm=r.get("cadence_spm"),
            stride_length_m=r.get("stride_length_m"),
            lap_type=r.get("lap_type") or "auto",
        )
        for r in rows
    ])
    return True


def _sync_splits(session, workout, act) -> bool:
    """Replace a workout's splits from the Stryd activity's computed km-splits."""
    splits = getattr(act, "splits", None)
    if not isinstance(splits, list) or not splits or not isinstance(splits[0], dict):
        return False
    rows = []
    for i, s in enumerate(splits, start=1):
        if not isinstance(s, dict):
            continue
        rows.append({
            "split_index": i,
            "distance_km": s.get("distance_km") or 0,
            "duration_seconds": s.get("duration_seconds") or 0,
            "moving_time_seconds": s.get("moving_time_seconds") or s.get("duration_seconds") or 0,
            "elapsed_time_seconds": s.get("elapsed_time_seconds") or s.get("duration_seconds") or 0,
            "avg_hr": s.get("avg_hr"),
            "avg_power": s.get("avg_power") if s.get("avg_power") is not None else s.get("avg_power_w"),
            "cadence_spm": s.get("cadence_spm"),
            "stride_length_m": s.get("stride_length_m"),
            "lap_type": "auto",
        })
    return _write_split_rows(session, workout, rows)


def write_activity_stream(workout_id, row_data: dict, session) -> bool:
    """Upsert one ``activity_streams`` row for the given workout.

    Uses INSERT … ON CONFLICT (workout_id) DO UPDATE so re-syncing is
    idempotent — the arrays are overwritten with freshly-downsampled data.
    Returns True if a row was written, False if row_data was empty/None.
    """
    if not row_data:
        return False

    from sqlalchemy.dialects.postgresql import insert as _pg_insert
    from backend.models import ActivityStream

    vals = {"workout_id": workout_id, **row_data}
    update_cols = {k: v for k, v in row_data.items()}

    stmt = (
        _pg_insert(ActivityStream)
        .values(**vals)
        .on_conflict_do_update(
            index_elements=["workout_id"],
            set_=update_cols,
        )
    )
    session.execute(stmt)
    return True


def _ingest_streams(session, all_acts, existing_workouts) -> None:
    """Write activity_streams rows for every workout that has stream data.

    Called after session.flush() so all workouts have UUIDs.  Failures on
    individual activities are logged and skipped — they must not abort the
    surrounding reconcile transaction.

    Also computes and persists Normalized Power from the power_w channel when
    present, using compute_normalized_power (pure; no DB access inside that fn).
    """
    from backend.services.activity_streams import (
        extract_strava_streams,
        extract_stryd_streams,
    )
    from backend.services.normalized_power import compute_normalized_power
    import logging
    _log = logging.getLogger(__name__)

    for source_type, act in all_acts:
        try:
            streams_payload = getattr(act, "streams_payload", None)
            if not streams_payload:
                continue
            if source_type == "strava":
                row_data, reason = extract_strava_streams(streams_payload, source="strava")
            else:
                row_data, reason = extract_stryd_streams(streams_payload, source="stryd")

            if reason:
                _log.debug("streams skipped", extra={"source": source_type, "reason": reason})
                continue

            # Find the workout that corresponds to this activity
            workout = _find_workout_for_activity(act, source_type, existing_workouts)
            if workout is None or workout.id is None:
                continue

            write_activity_stream(workout.id, row_data, session)

            # Compute NP from the power stream and persist on the workout.
            # sample_interval_seconds comes from row_data (never hardcoded here).
            power_samples = row_data.get("power_w")
            if power_samples:
                sample_interval = row_data.get("sample_interval_seconds", 1)
                np_val, _ = compute_normalized_power(power_samples, sample_interval)
                workout.np = np_val  # None when samples are present but insufficient
            else:
                workout.np = None

        except Exception as exc:
            _log.warning(
                "activity_streams ingest failed",
                extra={"source": source_type, "activity_id": getattr(act, "id", None), "error": str(exc)},
            )
        finally:
            # streams_payload is a deferred column lazy-loaded by the getattr
            # above; without expiring it every payload stays in the session's
            # identity map for the whole reconcile (~600 MB on a full sync).
            # Expire keeps peak memory at one payload at a time. No-op for
            # non-ORM stand-ins (unit tests pass SimpleNamespace activities).
            if hasattr(act, "_sa_instance_state"):
                try:
                    session.expire(act, ["streams_payload"])
                except Exception:  # noqa: BLE001 — cleanup must never fail ingest
                    pass


def _find_workout_for_activity(act, source_type: str, existing_workouts: list):
    """Return the workout matched to this activity, or None."""
    pk = act.id
    if source_type == "strava":
        for w in existing_workouts:
            if getattr(w, "strava_activity_pk", None) == pk:
                return w
    else:
        for w in existing_workouts:
            if getattr(w, "stryd_activity_pk", None) == pk:
                return w
    return None


def _find_duplicate_by_shape(act, source_type: str, existing_workouts: list):
    """#2354: same run saved by the other source when start times are missing or >5 min apart.

    Same day, other source only, duration AND distance within 10 % (dedupe.activity_matches_workout).
    Never matches a workout already linked to this source, and hidden runs are not in the list.
    """
    from backend.services.dedupe import activity_matches_workout, sources_of

    if act.start_time is None:
        return None
    day = to_bangkok(act.start_time).date()
    best = None
    for w in existing_workouts:
        if w.workout_date != day or getattr(w, "hidden_at", None) is not None:
            continue
        if w.workout_type not in ("run", "running", "race"):
            continue
        have = sources_of(w)
        if source_type in have or not have or "manual" in have:
            continue
        if activity_matches_workout(act.start_time, act.distance_km, act.duration_seconds, w):
            best = w if best is None else best
    return best


def _merge_source(current: str | None, new_source: str) -> str:
    if not current or current == new_source:
        return new_source
    if current == "manual":
        return current
    # Both strava and stryd present
    return "strava,stryd"


def reconcile_workouts(
    job_id,
    user_id,
    *,
    stryd_activity_ids: list[str] | None = None,
    strava_activity_ids: list[int] | None = None,
) -> None:
    """Merge strava_activities (and stryd_activities) into workouts.

    When stryd_activity_ids / strava_activity_ids are provided, only those source
    rows are merged (incremental sync). Otherwise every cached activity is processed.

    Phase transitions: sets 'reconciling'. Caller is responsible for mark_success.
    """
    from backend.db import engine
    from backend.models import Workout, StravaActivity, StrydActivity
    from backend.services import sync_jobs
    from backend.services.workout_merge import compute_best_values

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    sync_jobs.set_phase(uid, "reconciling")
    incremental = stryd_activity_ids is not None or strava_activity_ids is not None
    affected_workout_ids: set = set()

    with _Session(engine) as session:
        # -- Source activity load --
        # Strategy: load the source with explicit IDs first (incremental), then
        # derive a time window from those activities to scope the OTHER source.
        # This prevents a Stryd-only incremental sync from loading the entire
        # Strava table (and vice-versa).  Full syncs defer heavy JSONB columns.

        def _time_window(acts):
            times = [a.start_time for a in (acts or []) if a.start_time]
            if not times:
                return None, None
            return min(times) - _TOLERANCE, max(times) + _TOLERANCE

        if strava_activity_ids is not None:
            strava_acts = (
                session.query(StravaActivity)
                .filter(
                    StravaActivity.user_id == uid,
                    StravaActivity.strava_activity_id.in_(strava_activity_ids),
                )
                .options(
                    _defer(StravaActivity.streams_payload),
                    _defer(StravaActivity.detail_payload),
                    _undefer(StravaActivity.splits_metric),
                )
                .all()
            )
        else:
            # Resolved after Stryd load when doing a Stryd-only incremental sync.
            strava_acts = None if stryd_activity_ids is not None else (
                session.query(StravaActivity)
                .filter(StravaActivity.user_id == uid)
                .options(
                    _load_only(
                        StravaActivity.id, StravaActivity.user_id,
                        StravaActivity.strava_activity_id, StravaActivity.start_time,
                        StravaActivity.activity_type, StravaActivity.name,
                        StravaActivity.distance_km, StravaActivity.duration_seconds,
                        StravaActivity.elapsed_time_seconds,
                        StravaActivity.avg_hr, StravaActivity.avg_power_w,
                        StravaActivity.max_hr, StravaActivity.elevation_m,
                        StravaActivity.is_stryd_synced,
                        StravaActivity.splits_metric,
                    ),
                    _defer(StravaActivity.streams_payload),
                    _defer(StravaActivity.detail_payload),
                )
                .all()
            )

        try:
            if stryd_activity_ids is not None:
                stryd_acts = (
                    session.query(StrydActivity)
                    .filter(
                        StrydActivity.user_id == uid,
                        StrydActivity.stryd_activity_id.in_(stryd_activity_ids),
                    )
                    .options(_defer(StrydActivity.streams_payload))
                    .all()
                )
            else:
                # Resolved after Strava load when doing a Strava-only incremental sync.
                stryd_acts = None if strava_activity_ids is not None else (
                    session.query(StrydActivity)
                    .filter(StrydActivity.user_id == uid)
                    .options(
                        _load_only(
                            StrydActivity.id, StrydActivity.user_id,
                            StrydActivity.stryd_activity_id, StrydActivity.start_time,
                            StrydActivity.name, StrydActivity.distance_km,
                            StrydActivity.duration_seconds, StrydActivity.avg_hr,
                            StrydActivity.avg_power_w, StrydActivity.tss,
                            StrydActivity.grade_percent, StrydActivity.power_zones,
                        ),
                        _defer(StrydActivity.streams_payload),
                    )
                    .all()
                )
        except Exception:
            stryd_acts = []

        # Resolve deferred sources by scoping to the time window of the loaded source.
        if strava_acts is None:
            try:
                lo, hi = _time_window(stryd_acts)
                q = session.query(StravaActivity).filter(StravaActivity.user_id == uid)
                if lo is not None:
                    q = q.filter(StravaActivity.start_time.between(lo, hi))
                q = q.options(
                    _defer(StravaActivity.streams_payload),
                    _defer(StravaActivity.detail_payload),
                    _undefer(StravaActivity.splits_metric),
                )
                strava_acts = q.all()
            except Exception:
                strava_acts = []

        if stryd_acts is None:
            try:
                lo, hi = _time_window(strava_acts)
                q = session.query(StrydActivity).filter(StrydActivity.user_id == uid)
                if lo is not None:
                    q = q.filter(StrydActivity.start_time.between(lo, hi))
                q = q.options(_defer(StrydActivity.streams_payload))
                stryd_acts = q.all()
            except Exception:
                stryd_acts = []

        all_acts = [("strava", a) for a in strava_acts] + [("stryd", a) for a in stryd_acts]

        # Drop activities the user manually removed so we never recreate the
        # workout. Keyed by external id (strava bigint / stryd string) as text.
        from backend.models import RemovedActivity

        removed = set(
            session.query(RemovedActivity.source, RemovedActivity.external_id)
            .filter(RemovedActivity.user_id == uid)
            .all()
        )
        if removed:
            all_acts = [
                (st, a) for (st, a) in all_acts
                if (st, str(a.strava_activity_id if st == "strava" else a.stryd_activity_id)) not in removed
            ]

        strava_by_id = {a.id: a for a in strava_acts}
        stryd_by_id = {a.id: a for a in stryd_acts}

        # -- Existing workout load --
        # Incremental: scope the query to workouts that are already linked to
        # these source activities or fall within their time window (±tolerance).
        # This avoids loading every workout for daily syncs of 10 activities.
        # Full: load all workouts (no JSONB payloads, so this is manageable).
        if incremental and all_acts:
            strava_pks = [a.id for a in strava_acts]
            stryd_pks = [a.id for a in stryd_acts]
            start_times = [a.start_time for _, a in all_acts if a.start_time]
            conditions: list = []
            if strava_pks:
                conditions.append(Workout.strava_activity_pk.in_(strava_pks))
            if stryd_pks:
                conditions.append(Workout.stryd_activity_pk.in_(stryd_pks))
            if start_times:
                lo = min(start_times) - _TOLERANCE
                hi = max(start_times) + _TOLERANCE
                conditions.append(_and(Workout.start_time >= lo, Workout.start_time <= hi))
            existing_workouts: list = (
                session.query(Workout)
                .filter(Workout.user_id == uid, _or(*conditions))
                .all()
                if conditions else []
            )
        else:
            existing_workouts: list = session.query(Workout).filter(Workout.user_id == uid).all()

        sync_jobs.reset_progress(uid, total=len(all_acts))

        workout_index = _build_workout_index(existing_workouts)
        stryd_pairs = []
        strava_pairs = []
        touched_workouts: list = []
        for source_type, act in all_acts:
            matched = _find_in_index(act.start_time, workout_index, _TOLERANCE)
            if matched is None:
                matched = _find_by_linked_pk(source_type, act, existing_workouts)
            if matched is None and source_type == "stryd":
                matched = _find_stryd_partner_via_strava(
                    act, existing_workouts, strava_by_id, _TOLERANCE,
                )
            if matched is None:
                matched = _find_duplicate_by_shape(act, source_type, existing_workouts)
            if matched is not None and matched.start_time is None and act.start_time is not None:
                matched.start_time = act.start_time
                workout_index.setdefault(act.start_time.date(), []).append(matched)
            proxy = _make_proxy(
                act,
                source_type,
                matched,
                strava_by_id=strava_by_id,
                stryd_by_id=stryd_by_id,
            )
            best = compute_best_values(proxy)

            if matched:
                if source_type == "strava":
                    matched.strava_activity_pk = act.id
                    matched.source = _merge_source(matched.source, "strava")
                else:
                    matched.stryd_activity_pk = act.id
                    matched.source = _merge_source(matched.source, "stryd")
                _apply_best(matched, best)
                target = matched
            else:
                # Workout dates are BANGKOK-local, not UTC: a Sunday 06:36 BKK
                # run starts 23:36 UTC Saturday, and taking the UTC date filed
                # every early-morning (pre-07:00 BKK) workout under the previous
                # day — wrong day pill, and the BKK-correct week windows bucketed
                # the run into the previous week. Both Strava and Stryd raw
                # payloads confirm Asia/Bangkok as the activity timezone.
                wdate = to_bangkok(act.start_time).date() if act.start_time else today_bangkok()
                # Map the raw Strava sport_type to our canonical workout_type
                # (e.g. WeightTraining/Workout -> "strength"). Stryd activities
                # are always runs. Without this, a Strava strength session lands
                # as the raw "WeightTraining" string and the UI never shows the
                # exercise editor.
                if source_type == "strava":
                    from backend.services.workout_reconcile import _map_workout_type
                    wtype = _map_workout_type(getattr(act, "activity_type", None) or "")
                else:
                    wtype = "run"
                w = Workout(
                    user_id=uid,
                    workout_date=wdate,
                    name=best["best_name"] or getattr(act, "name", None) or "Untitled",
                    workout_type=wtype,
                    source=source_type,
                    start_time=act.start_time,
                )
                if source_type == "strava":
                    w.strava_activity_pk = act.id
                else:
                    w.stryd_activity_pk = act.id
                _apply_best(w, best)
                session.add(w)
                existing_workouts.append(w)
                if w.start_time is not None:
                    workout_index.setdefault(w.start_time.date(), []).append(w)
                target = w

            if source_type == "stryd":
                _apply_stryd_metrics(target, act)
                stryd_pairs.append((target, act))
            if source_type == "strava":
                strava_pairs.append((target, act))
                if getattr(act, "elapsed_time_seconds", None) is not None:
                    target.elapsed_time_seconds = act.elapsed_time_seconds

            touched_workouts.append(target)

            sync_jobs.increment(uid, current=1)

        # Flush so newly-created workouts have ids, then (re)build their splits
        # and ingest activity streams into activity_streams.
        session.flush()
        # Collect IDs while the session is still open — accessing ORM attributes
        # after session.commit() raises DetachedInstanceError (SQLAlchemy expires
        # all instance state on commit).
        affected_workout_ids = {w.id for w in touched_workouts if w.id is not None}
        filled_split_ids: set = set()
        for workout, act in stryd_pairs:
            if _sync_splits(session, workout, act):
                filled_split_ids.add(workout.id)
        # Strava 1 km splits_metric fill any run Stryd did not cover.
        for workout, act in strava_pairs:
            if workout.id in filled_split_ids:
                continue
            rows = strava_splits_metric_to_rows(strava_metric_from_activity(act))
            if _write_split_rows(session, workout, rows):
                filled_split_ids.add(workout.id)

        _ingest_streams(session, all_acts, existing_workouts)

        session.commit()

    # Derive TSS (fallback) + Zone-2 minutes for runs from the now-current splits.
    compute_run_metrics(
        user_id,
        workout_ids=affected_workout_ids if incremental else None,
    )

    # Match synced runs to planned races (same path as manual workout POST).
    try:
        from backend.services.race_auto_complete import backfill_planned_races

        with _Session(engine) as session:
            if backfill_planned_races(session, uid):
                session.commit()
    except Exception:
        _log.exception("race auto-complete after reconcile failed for user %s", uid)

    # Update the per-athlete best-effort duration curve for touched runs only.
    try:
        _update_duration_curves(
            uid,
            workout_ids=affected_workout_ids if incremental else None,
        )
    except Exception:
        _log.exception(
            "Duration curve update failed for user %s; sync will still complete", uid
        )

    try:
        from backend.services.data_version import bump_data_version

        with _Session(engine) as session:
            bump_data_version(session, uid)
            session.commit()
    except Exception:
        _log.exception("data_version bump after reconcile failed for user %s", uid)


def compute_run_metrics(user_id, workout_ids: set | list | None = None) -> None:
    """Per-run: fill zone2_minutes (time in the user's Zone-2 HR band) from the
    km-splits, and TSS via tss.py when a run has none (no Stryd stress).

    Thresholds + Zone-2 band come from user_preferences (defaults applied here).
    When workout_ids is set, only those runs are updated (incremental sync)."""
    from backend.db import engine
    from backend.models import UserPreferences, Workout, WorkoutSplit
    from backend.services.session_tss import refresh_workout_tss_storage
    from backend.services.tss import persist_running_tss

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    with _Session(engine) as session:
        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
        z_min = (prefs.zone2_hr_min if prefs and prefs.zone2_hr_min is not None else 130)
        z_max = (prefs.zone2_hr_max if prefs and prefs.zone2_hr_max is not None else 155)

        q = session.query(Workout).filter(Workout.user_id == uid, Workout.workout_type.ilike("run"))
        if workout_ids is not None:
            allowed = [wid if isinstance(wid, _uuid.UUID) else _uuid.UUID(str(wid)) for wid in workout_ids]
            q = q.filter(Workout.id.in_(allowed))
        runs = q.all()
        run_ids = [w.id for w in runs]
        splits_by: dict = {}
        if run_ids:
            for s in session.query(WorkoutSplit).filter(WorkoutSplit.workout_id.in_(run_ids)).all():
                splits_by.setdefault(s.workout_id, []).append(s)

        for w in runs:
            sp = splits_by.get(w.id, [])
            if sp:
                z2s = sum((s.duration_seconds or 0) for s in sp
                          if s.avg_hr is not None and z_min <= s.avg_hr <= z_max)
                easy_s = sum((s.duration_seconds or 0) for s in sp
                             if s.avg_hr is not None and s.avg_hr <= z_max)
                w.zone2_minutes = round(z2s / 60)
                w.easy_minutes = round(easy_s / 60)
            elif w.avg_hr is not None and w.duration_seconds:
                if z_min <= w.avg_hr <= z_max:
                    w.zone2_minutes = round(w.duration_seconds / 60)
                if w.avg_hr <= z_max:
                    w.easy_minutes = round(w.duration_seconds / 60)

            # Strava-only runs have no NP / Stryd stress. refresh_workout_tss_storage
            # only copies power/stryd columns, so tss stayed NULL and the week bar
            # counted 0 until a later PATCH. persist_running_tss fills pace/HR TSS.
            try:
                if w.tss is None and getattr(w, "tss_source", None) != "manual":
                    persist_running_tss(w.id, session)
                else:
                    refresh_workout_tss_storage(session, w)
            except Exception:
                _log.warning(
                    "TSS persist failed for workout %s; zone-2 still saved",
                    getattr(w, "id", None),
                    exc_info=True,
                )

        # Weeks touched by these runs — collected while attributes are still
        # loaded (before commit expires them).
        touched_weeks = {
            w.workout_date - timedelta(days=w.workout_date.weekday())
            for w in runs
            if w.workout_date is not None
        }

        session.commit()

    # Sync writes runs directly via reconcile, bypassing the workout CRUD
    # endpoints that normally trigger habit autofill. Re-run autofill for the
    # touched weeks so workout-sourced habits (e.g. Zone-2 minutes) pick up the
    # freshly-computed zone2_minutes. Runs after the commit above so autofill's
    # own session sees the persisted values.
    if touched_weeks:
        from backend.services.habit_autofill import recompute_autofill_for_week

        for ws in touched_weeks:
            try:
                recompute_autofill_for_week(uid, ws)
            except Exception:
                _log.warning(
                    "habit autofill failed after run-metrics for user %s week %s",
                    uid,
                    ws,
                    exc_info=True,
                )


def _update_duration_curves(user_id, workout_ids: set | list | None = None) -> None:
    """Rebuild the stored best-effort duration curve for run workouts of one athlete.

    Called automatically by reconcile_workouts after each sync completes. When
    workout_ids is set, only those runs are updated (incremental sync).
    """
    from backend.db import engine
    from backend.models import Workout
    from backend.services.duration_curve_best_effort import update_athlete_power_curve

    uid = user_id if isinstance(user_id, _uuid.UUID) else _uuid.UUID(str(user_id))
    with _Session(engine) as session:
        q = session.query(Workout.id).filter(
            Workout.user_id == uid, Workout.workout_type.ilike("run")
        )
        if workout_ids is not None:
            allowed = [wid if isinstance(wid, _uuid.UUID) else _uuid.UUID(str(wid)) for wid in workout_ids]
            q = q.filter(Workout.id.in_(allowed))
        run_ids = [row[0] for row in q.all()]

    for workout_id in run_ids:
        with _Session(engine) as session:
            update_athlete_power_curve(uid, workout_id, session)
