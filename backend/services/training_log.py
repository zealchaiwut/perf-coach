"""Training Log list query (moved out of the /api/training-log route, #2235).

One owner for the Log weeks: the web route and the phone bundle both call
``build_training_log``. Hooks (``tss_fn``, ``match_fn``, ``load_fn``) let the
route keep its historical patch points.
"""
from __future__ import annotations

from datetime import date as _date, timedelta
from typing import Any, Callable, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.models import (
    DailyMetric,
    PlannedSession,
    TrainingLoadSnapshot,
    UserPreferences,
    Workout,
    WorkoutExercise,
    WorkoutSplit,
)
from backend.services.plan_match_payload import (
    is_missed_planned as _is_missed_planned,
    planned_item_status as _planned_item_status,
    planned_source as _planned_source,
    planned_tss_estimate as _planned_tss_estimate,
)
from backend.services import source_registry as _source_registry
from backend.services.session_tss import session_tss as _session_tss
from backend.services.training_month import skip_label as _skip_label
from backend.services.workout_merge import clean_avg_hr
from backend.utils.time import today_bangkok


def _week_key_and_bounds(date_obj):
    from datetime import timedelta
    dow = date_obj.weekday()  # 0=Mon
    mon = date_obj - timedelta(days=dow)
    sun = mon + timedelta(days=6)
    return str(mon), str(sun)


def _week_label(mon_key: str, today: Optional[_date] = None) -> str:
    from datetime import date as _d2, timedelta
    today = today or today_bangkok()
    this_mon = today - timedelta(days=today.weekday())
    mon = _d2.fromisoformat(mon_key)
    if mon == this_mon:
        return "This week"
    sun = mon + timedelta(days=6)
    return mon.strftime("%b %-d") + "–" + str(sun.day)


def _metric_has_data(m: DailyMetric) -> bool:
    return any(
        v is not None
        for v in (m.energy, m.mood, m.resting_hr, m.hrv, m.sleep_hours, m.sleep_quality, m.notes)
    )


def _pace(workout_type: str, duration_seconds, distance_km) -> float | None:
    """Return seconds-per-km pace for run/bike workouts; None otherwise.

    Accepts the editor's free-text type values ("Running", "Race") as well as
    the canonical sync values ("run", "bike").
    """
    t = (workout_type or "").lower().strip()
    if not (t in ("run", "running", "race") or t.startswith(("bike", "ride", "cycl"))):
        return None
    if duration_seconds is None or distance_km is None or float(distance_km) == 0:
        return None
    return round(duration_seconds / float(distance_km), 2)


def _workout_list_tss(w, splits, prefs) -> float | None:
    """Counted session TSS for training-log list/chart rollups (read path — no DB write)."""
    del splits  # counted TSS uses stored dual-method values, not live recompute
    val = _session_tss(w, prefs=prefs or None).get("tss")
    return float(val) if val is not None else None


def _load_interpretation(ctl: float, atl: float, tsb: float) -> str:
    # inclusive thresholds per #259 TSB interpretation spec
    if tsb >= 5:
        label = "Fresh"
    elif tsb >= -5:
        label = "Neutral"
    elif tsb >= -15:
        label = "Productive (high load)"
    else:
        label = "Overreached (high risk)"

    if ctl > 60:
        return f"{label}, well-trained"
    elif ctl < 30:
        return f"{label}, undertrained"
    return label


def build_training_log(
    session: Session,
    uid,
    from_d: _date,
    to_d: _date,
    today: _date,
    *,
    types: Optional[str] = None,
    search: Optional[str] = None,
    include_rest: bool = False,
    include_load_context: bool = False,
    include_plan: bool = False,
    canonical_week_totals: bool = False,
    include_skipped: bool = False,
    tss_fn: Callable = _workout_list_tss,
    match_fn: Optional[Callable] = None,
    load_fn: Optional[Callable] = None,
) -> dict[str, Any]:
    from backend.services.plan_match_payload import plan_match_map

    _plan_match_map = match_fn or plan_match_map
    snap_ctl = snap_atl = snap_tsb = None
    q = session.query(Workout).filter(
        Workout.workout_date >= from_d,
        Workout.workout_date <= to_d,
        Workout.user_id == uid,
    )
    if types and types != "all":
        type_list = [t.strip().lower() for t in types.split(",") if t.strip()]
        q = q.filter(func.lower(Workout.workout_type).in_(type_list))
    if search:
        like = f"%{search}%"
        q = q.filter(or_(Workout.name.ilike(like), Workout.remarks.ilike(like)))
    workouts = q.order_by(Workout.workout_date.desc(), Workout.created_at.desc()).all()

    workout_dates = {str(w.workout_date) for w in workouts}

    rest_entries: list = []
    if include_rest and (not types or types == "all") and not search:
        mq = session.query(DailyMetric).filter(
            DailyMetric.metric_date >= from_d,
            DailyMetric.metric_date <= to_d,
            DailyMetric.user_id == uid,
        )
        metrics = mq.all()
        for m in metrics:
            if str(m.metric_date) not in workout_dates and _metric_has_data(m):
                rest_entries.append({
                    "date": str(m.metric_date),
                    "type": "rest",
                    "sleep_hours": float(m.sleep_hours) if m.sleep_hours is not None else None,
                    "energy": m.energy,
                    "mood": m.mood,
                    "resting_hr": m.resting_hr,
                    "metrics": {
                        "energy": m.energy,
                        "mood": m.mood,
                        "sleep_quality": m.sleep_quality,
                        "sleep_hours": float(m.sleep_hours) if m.sleep_hours is not None else None,
                        "resting_hr": m.resting_hr,
                        "hrv": m.hrv,
                        "notes": m.notes,
                    },
                })

    total_workout_days = 0
    today_snap = None
    if include_load_context:
        total_workout_days = (
            session.query(Workout.workout_date)
            .filter(Workout.user_id == uid)
            .distinct()
            .count()
        )
        if total_workout_days >= 7:
            today_snap = session.query(TrainingLoadSnapshot).filter(
                TrainingLoadSnapshot.user_id == uid,
                TrainingLoadSnapshot.snapshot_date == today,
            ).first()

    rollup_by_week: dict = {}
    splits_by_workout: dict = {}
    run_ids = [w.id for w in workouts if "run" in (w.workout_type or "").lower()]
    if run_ids:
        for sp in (
            session.query(WorkoutSplit)
            .filter(WorkoutSplit.workout_id.in_(run_ids))
            .order_by(WorkoutSplit.split_index)
        ):
            splits_by_workout.setdefault(sp.workout_id, []).append(sp)
    list_prefs = (
        session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
    )

    exercise_counts: dict = {}
    wids = [w.id for w in workouts]
    if wids:
        for row in (
            session.query(WorkoutExercise.workout_id, func.count(WorkoutExercise.id))
            .filter(WorkoutExercise.workout_id.in_(wids))
            .group_by(WorkoutExercise.workout_id)
        ):
            exercise_counts[row[0]] = int(row[1])

    # #2121: grouped sets summary for strength rows ("3×8 · 4×10").
    sets_summaries: dict = {}
    if exercise_counts:
        groups: dict = {}
        for ex in (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id.in_(list(exercise_counts)))
        ):
            if ex.sets and ex.reps:
                g = groups.setdefault(ex.workout_id, {})
                key = f"{int(ex.sets)}×{int(ex.reps)}"
                g[key] = g.get(key, 0) + 1
        for wid_, g in groups.items():
            sets_summaries[wid_] = " · ".join(
                k if n == 1 else f"{k} (×{n})" for k, n in g.items()
            )

    plan_matches = _plan_match_map(session, wids) if wids else {}

    if today_snap is not None:
        snap_ctl = round(today_snap.ctl, 1)
        snap_atl = round(today_snap.atl, 1)
        snap_tsb = round(today_snap.tsb, 1)

    workout_entries = [
        {
            "date": str(w.workout_date),
            "type": w.workout_type,
            "run_subtype": w.run_subtype,
            "id": str(w.id),
            "title": w.name,
            "duration_seconds": w.duration_seconds,
            "duration_minutes": round(w.duration_seconds / 60, 2) if w.duration_seconds is not None else None,
            "distance_km": float(w.distance_km) if w.distance_km is not None else None,
            "avg_hr": clean_avg_hr(w.avg_hr),
            "elevation_m": w.elevation_m,
            "average_pace_seconds_per_km": _pace(w.workout_type, w.duration_seconds, w.distance_km),
            "tss": tss_fn(
                w, splits_by_workout.get(w.id, []), list_prefs
            ),
            "source": w.source or w.tss_source or "manual",
            "strava_activity_url": w.strava_activity_url,  # issue #530: list/detail source parity
            "is_stryd_synced": w.stryd_activity_pk is not None,
            "has_strava": "strava" in _source_registry.parse_source(w.source) or w.strava_activity_pk is not None,
            "has_stryd": "stryd" in _source_registry.parse_source(w.source) or w.stryd_activity_pk is not None,
            "notes": w.remarks or "",
            "feeling": w.feeling,
            "session_effort": w.session_effort if isinstance(getattr(w, "session_effort", None), int) else None,
            "weight_context": w.remarks,
            "plan_match": plan_matches.get(str(w.id)),
            "speed_signal": w.speed_signal,
            "speed_signal_basis": w.speed_signal_basis,
            "exercise_count": exercise_counts.get(w.id, 0),
            "sets_summary": sets_summaries.get(w.id),
            "start_time": w.start_time.isoformat() if w.start_time else None,
            "avg_power": w.avg_power,
        }
        for w in workouts
    ]

    if include_plan:
        missed_rows = (
            session.query(PlannedSession)
            .filter(
                PlannedSession.status != "draft",
                PlannedSession.user_id == uid,
                PlannedSession.planned_date >= from_d,
                PlannedSession.planned_date <= to_d,
                PlannedSession.matched_workout_id.is_(None),
            )
            .all()
        )
        for p in missed_rows:
            _is_skipped = (p.status or "") == "skipped"
            if not _is_skipped and not _is_missed_planned(p, today):
                continue
            if search:
                term = search.lower()
                hay = ((p.name or "") + " " + (p.notes or "")).lower()
                if term not in hay:
                    continue
            planned_tss = None if _is_skipped else _planned_tss_estimate(session, p)
            planned_duration = None
            try:
                from backend.services.training_load import _planned_duration_minutes as _pdm
                mins = _pdm(p.session_type, p.structure)
                if mins:
                    planned_duration = int(round(float(mins) * 60))
            except Exception:
                planned_duration = None
            workout_entries.append(
                {
                    "date": str(p.planned_date),
                    "type": p.session_type,
                    "run_subtype": None,
                    "id": f"plan:{p.id}",
                    "title": p.name or p.session_type.title(),
                    "duration_seconds": planned_duration,
                    "duration_minutes": round(planned_duration / 60, 2) if planned_duration else None,
                    "distance_km": None,
                    "avg_hr": None,
                    "elevation_m": None,
                    "average_pace_seconds_per_km": None,
                    "tss": planned_tss,
                    "source": _planned_source(p.session_type),
                    "strava_activity_url": None,
                    "is_stryd_synced": False,
                    "has_strava": False,
                    "has_stryd": False,
                    "notes": p.notes or "",
                    "feeling": None,
                    "weight_context": None,
                    # #2081: a skipped session never carries a Matched chip.
                    "plan_match": None if _is_skipped else {
                        "planned_id": str(p.id),
                        "planned_name": p.name,
                        "planned_tss": planned_tss,
                        "source": _planned_source(p.session_type),
                    },
                    "planned_id": str(p.id),
                    "speed_signal": None,
                    "speed_signal_basis": None,
                    "exercise_count": 0,
                    "start_time": None,
                    "avg_power": None,
                    "row_kind": "skipped_plan" if _is_skipped else "missed_plan",
                    "skip_reason": p.skip_reason if _is_skipped else None,
                    "skip_label": _skip_label(p.skip_reason) if _is_skipped else None,
                    "planned_status": _planned_item_status(p, today),
                    "planned_structure": p.structure,
                }
            )

    if canonical_week_totals:
        from backend.services.weekly_rollup import bangkok_week_start
        from backend.services.week_view import week_views as _week_views
        from backend.services.week_view import week_views as _week_views

        for r in _week_views(
            str(uid),
            bangkok_week_start(from_d),
            bangkok_week_start(to_d),
            session=session,
            today=today,
        ):
            rollup_by_week[r["week_start"]] = r

    _annotate_names_and_types(session, uid, workouts, workout_entries)

    all_entries = workout_entries + rest_entries
    all_entries.sort(key=lambda e: e["date"], reverse=True)

    weeks_map: dict = {}
    week_order: list = []

    for entry in all_entries:
        d_obj = _date.fromisoformat(entry["date"])
        mon_key, sun_key = _week_key_and_bounds(d_obj)
        if mon_key not in weeks_map:
            weeks_map[mon_key] = {
                "week_start": mon_key,
                "week_end": sun_key,
                "label": _week_label(mon_key, today),
                "entries": [],
                "workouts": [],
                "skipped": [],
            }
            week_order.append(mon_key)
        if entry.get("row_kind") == "skipped_plan":
            # #2081: hidden from entries by default; listed apart for the
            # "N skipped" header link (or merged back with include_skipped).
            weeks_map[mon_key]["skipped"].append(entry)
            if not include_skipped:
                continue
        weeks_map[mon_key]["entries"].append(entry)
        if entry["type"] != "rest":
            weeks_map[mon_key]["workouts"].append(entry)

    week_order.sort(reverse=True)

    weeks = []
    for key in week_order:
        wk = weeks_map[key]
        ws = wk["workouts"]
        week_row = {
            "week_start": wk["week_start"],
            "week_end": wk["week_end"],
            "label": wk["label"],
            "entries": wk["entries"],
            "workouts": ws,
            "skipped": wk["skipped"],
            "skipped_count": len(wk["skipped"]),
            "summary": {
                "workout_count": len(ws),
                "total_distance_km": sum((w.get("distance_km") or 0) for w in ws),
                "total_tss": sum((w.get("tss") or 0) for w in ws),
                "total_time_minutes": sum((w.get("duration_minutes") or 0) for w in ws),
            },
        }
        if canonical_week_totals:
            rollup = rollup_by_week.get(key)
            if rollup is None:
                rollup = {}
            week_row["rollup"] = rollup
            week_row["summary"] = {
                "workout_count": rollup.get("session_count", len(ws)),
                "total_distance_km": rollup.get("distance_km", 0),
                "total_tss": rollup.get("tss_total", 0),
                "total_time_minutes": round((rollup.get("hours") or 0) * 60, 1),
                "planned_tss": rollup.get("planned_tss"),
                "target_tss": rollup.get("target_tss"),
            }
        weeks.append(week_row)

    response: dict = {"weeks": weeks}
    if include_load_context:
        load_context = None
        if total_workout_days >= 7:
            if snap_ctl is not None:
                lc_ctl = snap_ctl
                lc_atl = snap_atl
                lc_tsb = snap_tsb
            else:
                _load = (load_fn or _default_load)(str(uid), as_of=today)
                lc_ctl = round(_load["ctl"], 1)
                lc_atl = round(_load["atl"], 1)
                lc_tsb = round(_load["tsb"], 1)
            load_context = {
                "ctl": lc_ctl,
                "atl": lc_atl,
                "tsb": lc_tsb,
                "interpretation": _load_interpretation(lc_ctl, lc_atl, lc_tsb),
                "as_of": today.isoformat(),
            }
        response["load_context"] = load_context

    return response


def _default_load(*a, **k):
    from backend.services.training_load import current_load

    return current_load(*a, **k)


def _annotate_names_and_types(session: Session, uid, workouts, entries) -> None:
    """Additive row keys shared by web and phone: display_name (race name for a
    race-linked run), race_id and type_state (reviewed | suggested). One Race query."""
    from backend.models import Race
    from backend.services.race_roles import review_state
    from backend.services.revamp_home import workout_display_name
    from backend.services.week_view import infer_run_subtype, type_label, _workout_kind
    from backend.services.session_cards import detail_pill, kind_pill

    if not workouts:
        return
    race_by_wid = {
        r.workout_id: r
        for r in session.query(Race).filter(Race.user_id == uid, Race.workout_id.in_([w.id for w in workouts])).all()
    }
    by_id = {str(w.id): w for w in workouts}
    for e in entries:
        w = by_id.get(e.get("id"))
        if w is None:
            continue
        race = race_by_wid.get(w.id)
        kind = "race" if race is not None else _workout_kind(w)
        sub = infer_run_subtype(w) if kind in ("run", "race") else None
        dn = workout_display_name(w, race)
        e["display_name"] = dn["name"]
        e["display_subtitle"] = dn["subtitle"]
        e["race_id"] = str(race.id) if race is not None else None
        e["type_label"] = type_label(kind, "race" if kind == "race" else sub)
        e["kind_label"] = kind_pill(kind)
        e["detail_label"] = detail_pill({}, kind, type_label(kind, "race" if kind == "race" else sub))
        e["type_state"] = "reviewed" if review_state(w, race)["reviewed"] else "suggested"
