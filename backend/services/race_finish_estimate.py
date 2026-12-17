"""Race-day finish estimate for Coach — Performance-tab source of truth.

Matches the tip of ``_race_readiness_impl`` time_curve.projection[-1]
(estimated_finish_seconds on race day under zero-load taper), without
importing ``backend.main`` (worker-safe).

Preference order:
1. Latest ``RacePrediction`` row for the race (what the Plan/Performance
   bundle last *showed*).
2. Live recompute: End/Spd blend (or CTL/race-anchor ceiling) × capped TSB
   form factor → score_to_estimated_finish_time → calibration × Riegel floor.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from backend.utils.log import get_logger
from backend.utils.time import today_bangkok

_log = get_logger(__name__)

_TIME_CURVE_CEILING_TSB = 20.0
_WARMUP_DAYS = 180
DAILY_JUMP_WARN_SEC = 5 * 60


def estimate_move_from_history(
    history: list[tuple[date, int]],
    current_sec: int,
    today: date,
    *,
    min_sec: int = DAILY_JUMP_WARN_SEC,
    window_days: int = 7,
) -> dict[str, Any] | None:
    """Newest-first ``(date, predicted_seconds)`` older than ``today``.

    Skips days already within ``min_sec`` of the current estimate so a jump
    that happened yesterday still annotates as 'since {the last different day}'.
    """
    cutoff = today - timedelta(days=window_days)
    for day, sec in history:
        if day >= today or day < cutoff:
            continue
        if abs(int(current_sec) - int(sec)) >= min_sec:
            return {
                "since": day.isoformat(),
                "from_sec": int(sec),
                "delta_sec": int(current_sec) - int(sec),
            }
    return None


def warn_if_daily_estimate_jump(db, user_id, race, today: date, new_sec: int) -> None:
    """Log when the estimate moves more than 5 minutes with no new race/recal."""
    from backend.models import Race, RaceCalibration, RacePrediction

    prev = (
        db.query(RacePrediction)
        .filter(RacePrediction.race_id == race.id, RacePrediction.prediction_date < today)
        .order_by(RacePrediction.prediction_date.desc())
        .first()
    )
    if prev is None or prev.predicted_seconds is None:
        return
    delta = int(new_sec) - int(prev.predicted_seconds)
    if abs(delta) <= DAILY_JUMP_WARN_SEC:
        return
    new_race = (
        db.query(Race.id)
        .filter(Race.user_id == user_id, Race.status == "done", Race.race_date == today)
        .first()
    )
    recal = (
        db.query(RaceCalibration.id)
        .filter(RaceCalibration.user_id == user_id, RaceCalibration.race_date == today)
        .first()
    )
    if new_race is not None or recal is not None:
        return
    _log.warning(
        "race estimate moved %ss from %s to %s for race %s between %s and %s "
        "with no new race, recalibration or settings change",
        delta,
        prev.predicted_seconds,
        new_sec,
        getattr(race, "id", None),
        prev.prediction_date,
        today,
    )


def _fmt_hms(seconds: int | None) -> str | None:
    if seconds is None:
        return None
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}" if s else f"{h}:{m:02d}"
    return f"{m}:{s:02d}"


def _latest_shown_prediction(db, race_id) -> dict | None:
    """Most recent RacePrediction for this race (Performance/Plan shown estimate)."""
    try:
        from backend.models import RacePrediction

        row = (
            db.query(RacePrediction)
            .filter(RacePrediction.race_id == race_id)
            .order_by(RacePrediction.prediction_date.desc())
            .first()
        )
        if row is None or row.predicted_seconds is None:
            return None
        band = row.band_seconds
        return {
            "est_sec": int(row.predicted_seconds),
            "band_sec": int(band) if band is not None else None,
            "source": "race_prediction",
            "as_of": row.prediction_date.isoformat() if row.prediction_date else None,
        }
    except Exception as exc:
        _log.warning("RacePrediction lookup failed: %s", exc)
        return None


def _compute_race_day_estimate(
    db,
    user_id,
    race,
    today: date,
) -> dict[str, Any]:
    """Live recompute of race-day tip (same chain as readiness time_curve)."""
    from backend.models import Race, UserPreferences, EconomyCeilingSnapshot
    from backend.services.training_load import (
        daily_tss_series,
        compute_load_curves,
        resolve_user_ewma_days,
    )
    from backend.services.projection import project_fitness, capped_form_factor
    from backend.services.score_ceiling import (
        ceiling_from_b_race_result,
        projected_ctl_to_score_ceiling,
    )
    from backend.services.race_finish_estimator import (
        score_to_estimated_finish_time,
        speed_weight_for_distance,
    )
    from backend.services.race_calibration import load_calibrations, combined_correction
    from backend.services.riegel import riegel_project

    if race.distance_km is None or race.race_date is None:
        return {"unavailable": True, "reason": "race missing distance or date"}
    if race.race_date <= today:
        return {"unavailable": True, "reason": "race date not in the future"}

    distance_km = float(race.distance_km)
    prefs = (
        db.query(UserPreferences)
        .filter(UserPreferences.user_id == user_id)
        .first()
    )
    threshold_pace = prefs.threshold_pace_seconds_per_km if prefs else None
    thresholds = {"threshold_pace_seconds_per_km": threshold_pace}

    warmup_start = today - timedelta(days=_WARMUP_DAYS)
    tss_series = daily_tss_series(str(user_id), warmup_start, today)
    if not tss_series:
        return {"unavailable": True, "reason": "no training-load history"}
    ctl_days, atl_days = resolve_user_ewma_days(str(user_id))
    load_curves = compute_load_curves(tss_series, ctl_days=ctl_days, atl_days=atl_days)
    if not load_curves:
        return {"unavailable": True, "reason": "empty load curves"}
    last_row = load_curves[-1]

    days_to_race = (race.race_date - today).days
    if days_to_race <= 0:
        return {"unavailable": True, "reason": "race date not in the future"}

    proj_series = project_fitness(
        planned_load=[0.0] * days_to_race,
        start_ctl=float(last_row["ctl"]),
        start_atl=float(last_row["atl"]),
        start_date=today,
    )
    if not proj_series:
        return {"unavailable": True, "reason": "fitness projection empty"}
    race_day = max(proj_series.keys())
    day_data = proj_series[race_day]

    from backend.services.score_reader import get_scores

    overall = get_scores(user_id, as_of=today).get("overall") or {}
    end_score = (overall.get("endurance") or {}).get("score")
    spd_score = (overall.get("speed") or {}).get("score")
    end_score = float(end_score) if end_score is not None else None
    spd_score = float(spd_score) if spd_score is not None else None
    # Base score: End/Spd blend (same reader as score cards) → race-anchor → CTL ceiling
    blend_base: float | None = None
    if end_score is not None:
        w_s = speed_weight_for_distance(distance_km) if spd_score is not None else 0.0
        blend_base = w_s * (spd_score or 0.0) + (1.0 - w_s) * end_score

    race_anchor: float | None = None
    if threshold_pace and float(threshold_pace) > 0:
        anchor_cut = today - timedelta(days=90)
        done = (
            db.query(Race)
            .filter(
                Race.user_id == user_id,
                Race.status == "done",
                Race.actual_time_seconds.isnot(None),
                Race.distance_km.isnot(None),
                Race.race_date >= anchor_cut,
            )
            .all()
        )
        for dr in done:
            c = ceiling_from_b_race_result(
                dr.actual_time_seconds,
                float(dr.distance_km),
                float(threshold_pace),
            )
            ec = c.get("endurance_ceiling")
            if ec is not None and (race_anchor is None or ec > race_anchor):
                race_anchor = ec

    snap_rows = (
        db.query(EconomyCeilingSnapshot)
        .filter(EconomyCeilingSnapshot.user_id == user_id)
        .order_by(EconomyCeilingSnapshot.snapshot_date.asc())
        .all()
    )
    stimulus_history = [(r.snapshot_date, r.economy_stimulus) for r in snap_rows]

    if blend_base is not None:
        base = blend_base
    elif race_anchor is not None:
        base = race_anchor
    else:
        base = projected_ctl_to_score_ceiling(
            float(day_data["ctl"]),
            stimulus_history=stimulus_history,
            reference_date=today,
        )["endurance_ceiling"]

    form_factor = capped_form_factor(float(day_data["tsb"]), _TIME_CURVE_CEILING_TSB)
    expressible = base * form_factor
    raw = score_to_estimated_finish_time(expressible, thresholds, distance_km)
    seconds = raw.get("estimated_finish_seconds")
    if seconds is None:
        return {"unavailable": True, "reason": "estimator returned no finish time"}

    cal_rows = load_calibrations(str(user_id), db)
    correction = combined_correction(cal_rows, distance_km, today=today).get("correction") or 1.0
    pre_correction_sec = int(seconds)
    seconds = int(round(float(seconds) * float(correction)))
    post_correction_sec = int(seconds)

    # Riegel floor from demonstrated races in last 90d
    anchor_cut = today - timedelta(days=90)
    done_races = (
        db.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "done",
            Race.actual_time_seconds.isnot(None),
            Race.distance_km.isnot(None),
            Race.race_date >= anchor_cut,
            Race.race_date <= min(race_day, today),
        )
        .all()
    )
    caps = []
    for dr in done_races:
        eq = riegel_project(dr.actual_time_seconds, float(dr.distance_km), distance_km)
        if eq is not None:
            caps.append(int(eq))
    if caps:
        seconds = min(seconds, min(caps))

    guard_info = None
    try:
        from backend.models import Workout
        from backend.services.estimate_guard import apply_guard, GUARD_WINDOW_DAYS, LONG_RUN_KM

        g_cut = today - timedelta(days=GUARD_WINDOW_DAYS)
        g_races = (
            db.query(Race)
            .filter(
                Race.user_id == user_id,
                Race.status == "done",
                Race.actual_time_seconds.isnot(None),
                Race.distance_km.isnot(None),
                Race.race_date >= g_cut,
                Race.race_date <= today,
            )
            .all()
        )
        g_long = [
            r[0]
            for r in db.query(Workout.workout_date)
            .filter(
                Workout.user_id == user_id,
                Workout.distance_km >= LONG_RUN_KM,
                Workout.workout_date >= g_cut,
                Workout.workout_date <= today,
            )
            .all()
        ]
        seconds, guard_info = apply_guard(
            int(seconds),
            [(r.race_date, float(r.distance_km), int(r.actual_time_seconds)) for r in g_races],
            g_long,
            today,
            priority=getattr(race, "priority", None),
            distance_km=distance_km,
        )
    except Exception as exc:  # guard must never break the estimate
        _log.warning("estimate guard failed: %s", exc)

    cb_pct = float(day_data.get("confidence_band") or 0)
    band_sec = int(seconds * cb_pct / 100.0) if cb_pct else None

    from backend.services.race_finish_estimator import blended_scores_estimate

    basis = blended_scores_estimate(
        end_score, spd_score, distance_km, thresholds,
    ).get("basis") or {}
    blend_pace = basis.get("blended_pace_seconds_per_km")
    blend_weight = basis.get("speed_weight")
    if blend_weight is None:
        blend_weight = speed_weight_for_distance(distance_km) if spd_score is not None else 0.0
    correction_factor = float(correction)
    final_seconds = int(seconds)
    fitness_factor = None
    if blend_pace and distance_km and correction_factor:
        denom = float(blend_pace) * float(distance_km) * correction_factor
        if denom:
            fitness_factor = final_seconds / denom

    return {
        "unavailable": False,
        "est_sec": int(seconds),
        "band_sec": band_sec,
        "source": "performance_time_curve",
        "as_of": today.isoformat(),
        "race_day": race_day.isoformat() if hasattr(race_day, "isoformat") else str(race_day),
        "form_factor": float(form_factor),
        "correction": float(correction),
        "pre_correction_sec": pre_correction_sec,
        "post_correction_sec": post_correction_sec,
        "end_score": end_score,
        "spd_score": spd_score,
        "blend_score": float(blend_base) if blend_base is not None else None,
        "projected_ctl": float(day_data["ctl"]),
        "speed_weight": float(blend_weight) if blend_weight is not None else 0.0,
        "base_endurance_pace": basis.get("endurance_pace_seconds_per_km"),
        "base_speed_pace": basis.get("speed_pace_seconds_per_km"),
        "blend_weight": float(blend_weight) if blend_weight is not None else None,
        "blend_pace": float(blend_pace) if blend_pace is not None else None,
        "fitness_factor": float(fitness_factor) if fitness_factor is not None else None,
        "correction_factor": correction_factor,
        "final_seconds": final_seconds,
        "ctl_now": float(last_row["ctl"]),
        "guard": guard_info,
    }


def estimate_on(db, user_id, race, as_of: date) -> dict[str, Any]:
    """Finish estimate as it would have been on ``as_of``.

    Same scores, calibration and CTL projection as the live estimate — the
    backfill and today's row both call this so the history line meets Now.
    """
    live = _compute_race_day_estimate(db, user_id, race, as_of)
    if live.get("unavailable"):
        return live
    est = live.get("est_sec")
    band = live.get("band_sec")
    out = {
        "unavailable": False,
        "est_sec": est,
        "est_label": _fmt_hms(est) if est is not None else None,
        "band_sec": band,
        "uncertainty_min": int(round(band / 60)) if band else None,
        "source": live.get("source") or "performance_time_curve",
        "reason": None,
    }
    for k in (
        "form_factor", "correction", "pre_correction_sec", "post_correction_sec",
        "end_score", "spd_score", "blend_score", "projected_ctl", "speed_weight",
        "base_endurance_pace", "base_speed_pace", "blend_weight", "blend_pace",
        "fitness_factor", "correction_factor", "final_seconds", "ctl_now",
    ):
        if k in live:
            out[k] = live[k]
    return out


def _estimate_race_finish_uncached(db, user_id, race, today: date) -> dict[str, Any]:
    """Return race-day finish estimate for Coach Dream / projection facts.

    Shape::
        {
          "unavailable": bool,
          "est_sec": int | None,
          "est_label": str | None,
          "band_sec": int | None,
          "uncertainty_min": int | None,
          "source": str,
          "reason": str | None,
        }
    """
    try:
        shown = _latest_shown_prediction(db, race.id)
        if shown and shown.get("as_of"):
            try:
                from backend.services.data_version import get_data_version

                pred_dv = shown.get("data_version")
                cur_dv = get_data_version(db, user_id)
                if pred_dv is not None and int(pred_dv) != int(cur_dv):
                    shown = None
            except (TypeError, ValueError):
                pass

        live = _compute_race_day_estimate(db, user_id, race, today)
        if live.get("unavailable"):
            # Stale shown prediction still better than inventing CTL-ratio times
            if shown and shown.get("est_sec"):
                est = shown["est_sec"]
                band = shown.get("band_sec")
                return {
                    "unavailable": False,
                    "est_sec": est,
                    "est_label": _fmt_hms(est),
                    "band_sec": band,
                    "uncertainty_min": int(round(band / 60)) if band else None,
                    "source": "race_prediction_stale",
                    "reason": live.get("reason"),
                }
            return {
                "unavailable": True,
                "est_sec": None,
                "est_label": None,
                "band_sec": None,
                "uncertainty_min": None,
                "source": "none",
                "reason": live.get("reason") or "unavailable",
            }

        est = live["est_sec"]
        band = live.get("band_sec")
        out = {
            "unavailable": False,
            "est_sec": est,
            "est_label": _fmt_hms(est),
            "band_sec": band,
            "uncertainty_min": int(round(band / 60)) if band else None,
            "source": live.get("source") or "performance_time_curve",
            "reason": None,
        }
        for k in (
            "form_factor", "correction", "pre_correction_sec", "post_correction_sec",
            "end_score", "spd_score",
            "blend_score", "projected_ctl", "speed_weight",
            "base_endurance_pace", "base_speed_pace", "blend_weight", "blend_pace",
            "fitness_factor", "correction_factor", "final_seconds", "ctl_now", "guard",
        ):
            if k in live:
                out[k] = live[k]
        return out
    except Exception as exc:
        _log.warning("estimate_race_finish failed: %s", exc, exc_info=True)
        return {
            "unavailable": True,
            "est_sec": None,
            "est_label": None,
            "band_sec": None,
            "uncertainty_min": None,
            "source": "error",
            "reason": str(exc),
        }


def estimate_race_finish(
    user_id,
    race,
    today: date | None = None,
    db=None,
) -> dict[str, Any]:
    """Return race-day finish estimate for Coach Dream / projection facts."""
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.services.derived_cache import get_or_compute

    today = today or today_bangkok()
    _own = db is None
    if _own:
        db = Session(engine)

    try:
        race_id = getattr(race, "id", None)
        if race_id is not None and db is not None:
            key = f"derived:race_estimate:v2:{race_id}"
            return get_or_compute(
                db,
                user_id,
                key,
                today,
                lambda: _estimate_race_finish_uncached(db, user_id, race, today),
            )
        return _estimate_race_finish_uncached(db, user_id, race, today)
    finally:
        if _own:
            db.close()
