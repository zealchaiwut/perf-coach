"""Race calibration — the real recalibrate-from-race loop.

projection._recalibrate_from_race was a NotImplementedError stub and the
Performance tab's "last recalibrated" card just echoed the last done race's
updated_at — finished races never actually taught the model anything beyond
the 90-day race-anchor ceiling (which silently expires). This module closes
the loop:

  1. When a race is finished (status done + actual_time_seconds), compare
     what the RAW model would have predicted on race eve (a deterministic
     backcast from data as-of that date) against the actual result, and
     persist one ``race_calibrations`` row: predicted, actual, and
     ``correction = actual / predicted`` (UNclamped in storage).
  2. Every future finish estimate is multiplied by the weighted blend of
     those corrections — recency-weighted (half-life
     ``RECENCY_HALF_LIFE_DAYS``) AND distance-similarity-weighted (a race at
     2× / ½× the target distance counts half), combined as a weighted
     geometric mean and clamped to ``CORRECTION_CLAMP`` so one anomalous
     race can never hijack the model.

Corrections always measure the UNCORRECTED estimate chain (backcast without
any prior correction applied) — each calibration is an independent sample of
raw-model bias, and the applied correction is their blend. Persisted
``race_predictions`` rows (what was actually shown to the athlete, correction
included) are kept as honest residual history for a future learned band, not
consumed by the correction math. Unlike the 90-day anchor/floor, the blended
correction never expires — it only fades by being averaged with newer races.

Pure functions where possible; DB access is confined to the thin wrappers at
the bottom. See docs/calculations/projection.md §3.
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any, Optional
from backend.utils.time import today_bangkok

_log = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────
# Clamp on the APPLIED (blended) correction — a single race can legitimately
# run ±10% off the model (weather, course, pacing error); anything beyond
# that applied blindly would let one anomaly hijack every future estimate.
CORRECTION_CLAMP: tuple[float, float] = (0.90, 1.10)
# Recency: a calibration this many days old carries half the weight of one
# from today.
RECENCY_HALF_LIFE_DAYS: float = 180.0
# Plausibility window on INDIVIDUAL corrections entering the blend. A real
# race legitimately runs within ~±25-30% of a sane model; a correction
# outside this window means the BACKCAST was broken (cold-start model with
# almost no history — seen live: a race predicted at 2:42 that the athlete
# ran in 1:51, correction 0.69), not that the model has a 30% bias. Such
# rows stay stored (honest history) but are excluded from the blend.
CORRECTION_PLAUSIBLE_RANGE: tuple[float, float] = (0.75, 1.33)
# Distance similarity: weight = exp(-|ln(d_target / d_race)|) — a race at 2×
# or ½× the target distance carries weight 0.5; same distance carries 1.0.
# (ln-ratio symmetric, so 10k→half and half→10k weigh the same.)
_TIME_CURVE_CEILING_TSB: float = 20.0  # mirrors main._TIME_CURVE_CEILING_TSB
_BACKCAST_WARMUP_DAYS: int = 180
_ANCHOR_WINDOW_DAYS: int = 90


# ── Pure: weighting + blend ──────────────────────────────────────────────────

def calibration_weight(
    cal_race_date: date,
    cal_distance_km: float,
    target_distance_km: Optional[float],
    today: date,
    excluded: bool = False,
) -> float:
    """Combined recency × distance-similarity weight for one calibration.
    An athlete-excluded calibration (#2267) carries no weight."""
    if excluded:
        return 0.0
    age_days = max(0, (today - cal_race_date).days)
    recency_w = 0.5 ** (age_days / RECENCY_HALF_LIFE_DAYS)
    if not target_distance_km or not cal_distance_km or cal_distance_km <= 0 or target_distance_km <= 0:
        distance_w = 1.0
    else:
        distance_w = math.exp(-abs(math.log(float(target_distance_km) / float(cal_distance_km))))
    return recency_w * distance_w


def combined_correction(
    calibrations: list[dict],
    target_distance_km: Optional[float],
    today: Optional[date] = None,
) -> dict[str, Any]:
    """Blend stored calibrations into one applied correction factor.

    calibrations: [{"race_date": date, "distance_km": float, "correction": float}]
    Returns {"correction": float (clamped, 1.0 when no data), "n": int,
             "raw_correction": float|None (unclamped blend)}.

    Weighted GEOMETRIC mean — corrections are multiplicative factors, so the
    arithmetic mean of e.g. 0.5 and 2.0 (1.25) would claim a bias that isn't
    there; the geometric mean (1.0) doesn't.
    """
    today = today or today_bangkok()
    num = 0.0
    den = 0.0
    n = 0
    lo_p, hi_p = CORRECTION_PLAUSIBLE_RANGE
    for c in calibrations:
        if c.get("excluded"):
            continue
        corr = c.get("correction")
        if not isinstance(corr, (int, float)) or corr <= 0:
            continue
        if not (lo_p <= corr <= hi_p):
            # Broken backcast (cold-start model), not model bias — skip.
            continue
        w = calibration_weight(c["race_date"], float(c.get("distance_km") or 0), target_distance_km, today)
        if w <= 0:
            continue
        num += w * math.log(float(corr))
        den += w
        n += 1
    if n == 0 or den <= 0:
        return {"correction": 1.0, "n": 0, "raw_correction": None}
    raw = math.exp(num / den)
    lo, hi = CORRECTION_CLAMP
    return {"correction": max(lo, min(hi, raw)), "n": n, "raw_correction": round(raw, 4)}


def blend_breakdown(
    calibrations: list[dict],
    target_distance_km: Optional[float],
    today: Optional[date] = None,
) -> dict[str, Any]:
    """Per-race weights behind ``combined_correction`` — the same inclusion
    rules (not excluded, plausible correction, weight > 0), so the "Based on"
    line can never disagree with the estimate. ``share`` is the weight
    normalised to sum to 1 across used races.
    Returns {"correction", "n", "races": {race_id: {used, weight, share}}}."""
    today = today or today_bangkok()
    lo_p, hi_p = CORRECTION_PLAUSIBLE_RANGE
    weights: dict[str, float] = {}
    out: dict[str, dict] = {}
    for c in calibrations:
        rid = str(c.get("race_id"))
        corr = c.get("correction")
        ok = (
            not c.get("excluded")
            and isinstance(corr, (int, float))
            and corr > 0
            and lo_p <= corr <= hi_p
        )
        w = calibration_weight(
            c["race_date"], float(c.get("distance_km") or 0), target_distance_km, today,
            excluded=bool(c.get("excluded")),
        ) if ok else 0.0
        if w > 0:
            weights[rid] = w
        out[rid] = {"used": w > 0, "weight": round(w, 4), "share": 0.0}
    total = sum(weights.values())
    for rid, w in weights.items():
        out[rid]["share"] = round(w / total, 2) if total > 0 else 0.0
    blend = combined_correction(calibrations, target_distance_km, today=today)
    return {"correction": blend["correction"], "n": blend["n"], "races": out}


# ── Backcast: what the raw model predicted on race eve ──────────────────────

def backcast_prediction(user_id: str, race, db) -> Optional[int]:
    """Deterministically recompute the RAW model's race-eve finish estimate
    for ``race``, using only data dated before the race: load curves as-of
    the eve, race-anchor ceiling / Riegel floor from OTHER races finished in
    the 90 days before it, expressible-score TSB factor — the same chain
    _race_readiness_impl runs, minus any calibration correction (see module
    docstring). Returns predicted seconds, or None when it can't be formed
    (no distance, no load history, estimator returns nothing).

    Uses TODAY's threshold_pace preference — historical preference values
    aren't versioned; documented approximation.
    """
    from backend.models import Race, UserPreferences
    from backend.services.training_load import (
        daily_tss_series,
        compute_load_curves,
        resolve_user_ewma_days,
    )
    from backend.services.score_ceiling import (
        ceiling_from_b_race_result,
        projected_ctl_to_score_ceiling,
    )
    from backend.services.projection import capped_form_factor
    from backend.services.race_finish_estimator import score_to_estimated_finish_time
    from backend.services.riegel import riegel_project

    if race.distance_km is None or race.race_date is None:
        return None
    distance = float(race.distance_km)
    eve = race.race_date - timedelta(days=1)

    prefs = (
        db.query(UserPreferences)
        .filter(UserPreferences.user_id == race.user_id)
        .first()
    )
    threshold_pace = prefs.threshold_pace_seconds_per_km if prefs else None

    series = daily_tss_series(str(user_id), eve - timedelta(days=_BACKCAST_WARMUP_DAYS), eve)
    if not series:
        return None
    ctl_days, atl_days = resolve_user_ewma_days(str(user_id))
    curves = compute_load_curves(series, ctl_days=ctl_days, atl_days=atl_days)
    rows = [r for r in curves if r["date"] <= eve]
    if not rows:
        return None
    eve_row = rows[-1]

    prior_races = (
        db.query(Race)
        .filter(
            Race.user_id == race.user_id,
            Race.id != race.id,
            Race.status == "done",
            Race.actual_time_seconds.isnot(None),
            Race.distance_km.isnot(None),
            Race.race_date >= eve - timedelta(days=_ANCHOR_WINDOW_DAYS),
            Race.race_date <= eve,
        )
        .all()
    )

    anchor = None
    if threshold_pace and float(threshold_pace) > 0:
        for pr in prior_races:
            c = ceiling_from_b_race_result(
                pr.actual_time_seconds, float(pr.distance_km), float(threshold_pace)
            )
            ec = c.get("endurance_ceiling")
            if ec is not None and (anchor is None or ec > anchor):
                anchor = ec
    if anchor is not None:
        base = anchor
    else:
        base = projected_ctl_to_score_ceiling(eve_row["ctl"], reference_date=eve)["endurance_ceiling"]

    expressible = base * capped_form_factor(eve_row["tsb"], _TIME_CURVE_CEILING_TSB)
    est = score_to_estimated_finish_time(
        expressible, {"threshold_pace_seconds_per_km": threshold_pace}, distance
    )
    seconds = est.get("estimated_finish_seconds")
    if seconds is None:
        return None

    # Riegel floor from the same prior races — part of the raw model.
    caps = [
        riegel_project(pr.actual_time_seconds, float(pr.distance_km), distance)
        for pr in prior_races
    ]
    caps = [c for c in caps if c is not None]
    if caps:
        seconds = min(seconds, min(caps))
    return int(seconds)


# ── DB wrappers ──────────────────────────────────────────────────────────────

def recalibrate_race(user_id: str, race, db) -> Optional[dict]:
    """Compute + upsert the ``race_calibrations`` row for one finished race.
    Returns the calibration dict, or None when a prediction can't be formed."""
    from sqlalchemy.dialects.postgresql import insert as _pg_insert
    from backend.models import RaceCalibration

    if race.actual_time_seconds is None or race.status != "done":
        return None
    predicted = backcast_prediction(user_id, race, db)
    if predicted is None or predicted <= 0:
        return None
    correction = round(float(race.actual_time_seconds) / float(predicted), 4)

    values = {
        "user_id": race.user_id,
        "race_id": race.id,
        "race_date": race.race_date,
        "distance_km": race.distance_km,
        "predicted_seconds": int(predicted),
        "actual_seconds": int(race.actual_time_seconds),
        "correction": correction,
        "source": "backcast",
    }
    stmt = (
        _pg_insert(RaceCalibration)
        .values(**values)
        .on_conflict_do_update(index_elements=["race_id"], set_={
            k: v for k, v in values.items() if k not in ("user_id", "race_id")
        })
    )
    db.execute(stmt)
    db.commit()
    return {
        "race_id": str(race.id),
        "race_date": race.race_date.isoformat(),
        "predicted_seconds": int(predicted),
        "actual_seconds": int(race.actual_time_seconds),
        "correction": correction,
    }


def ensure_calibrations(user_id: str, db) -> int:
    """Lazily create calibrations for every finished race that lacks one —
    the single choke point (called from the plan bundle) that makes the loop
    self-healing regardless of which endpoint marked the race done. Returns
    how many rows were created."""
    from backend.models import Race, RaceCalibration

    done = (
        db.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "done",
            Race.actual_time_seconds.isnot(None),
            Race.distance_km.isnot(None),
        )
        .all()
    )
    if not done:
        return 0
    have = {
        row.race_id
        for row in db.query(RaceCalibration.race_id)
        .filter(RaceCalibration.race_id.in_([r.id for r in done]))
        .all()
    }
    from backend.services.race_roles import recalibrates

    created = 0
    for race in done:
        if race.id in have:
            continue
        if not recalibrates(race):
            continue
        try:
            if recalibrate_race(user_id, race, db) is not None:
                created += 1
        except Exception:
            _log.warning("recalibrate_race failed for race %s", race.id, exc_info=True)
            db.rollback()
    return created


def load_calibrations(user_id: str, db) -> list[dict]:
    """Stored calibrations for a user, shaped for combined_correction.

    Only races whose role recalibrates the projection (``pb`` / ``a_race`` —
    see ``race_roles``) are returned; ``long_run`` and ``fun`` races never
    move the model correction.
    """
    from backend.models import Race, RaceCalibration
    from backend.services.race_roles import recalibrates

    rows = (
        db.query(RaceCalibration, Race)
        .join(Race, Race.id == RaceCalibration.race_id)
        .filter(RaceCalibration.user_id == user_id)
        .order_by(RaceCalibration.race_date.desc())
        .all()
    )
    return [
        {
            "race_id": str(r.race_id),
            "race_date": r.race_date,
            "distance_km": float(r.distance_km),
            "correction": float(r.correction),
            "predicted_seconds": r.predicted_seconds,
            "actual_seconds": r.actual_seconds,
            "source": getattr(r, "source", None),
            "excluded": bool(getattr(r, "excluded", False)),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r, race in rows
        if recalibrates(race)
    ]


def record_prediction(user_id: str, race_id, predicted_seconds: int, band_seconds, db,
                      prediction_date: Optional[date] = None) -> None:
    """Upsert a shown prediction for a race (one row per race per day).
    Honest residual history for a future learned band — never consumed by
    the correction math (see module docstring). Best-effort: failures log
    and never break the caller."""
    from sqlalchemy.dialects.postgresql import insert as _pg_insert
    from backend.models import RacePrediction

    try:
        stmt = (
            _pg_insert(RacePrediction)
            .values(
                user_id=user_id,
                race_id=race_id,
                prediction_date=prediction_date or today_bangkok(),
                predicted_seconds=int(predicted_seconds),
                band_seconds=int(band_seconds) if band_seconds is not None else None,
            )
            .on_conflict_do_update(
                index_elements=["race_id", "prediction_date"],
                set_={
                    "predicted_seconds": int(predicted_seconds),
                    "band_seconds": int(band_seconds) if band_seconds is not None else None,
                },
            )
        )
        db.execute(stmt)
        db.commit()
    except Exception:
        _log.warning("record_prediction failed for race %s", race_id, exc_info=True)
        db.rollback()


def record_todays_predictions(db, user_id, today: Optional[date] = None) -> int:
    """Upsert today's shown prediction for every planned upcoming race.

    One row per race per Bangkok day (``record_prediction`` ON CONFLICT).
    Returns how many races were recorded. Best-effort per race (#1937).
    """
    from backend.models import Race
    from backend.services.race_finish_estimate import estimate_on, warn_if_daily_estimate_jump

    day = today or today_bangkok()
    races = (
        db.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "planned",
            Race.race_date >= day,
        )
        .all()
    )
    n = 0
    for race in races:
        try:
            est = estimate_on(db, user_id, race, day)
            if est.get("unavailable") or est.get("est_sec") is None:
                continue
            warn_if_daily_estimate_jump(db, user_id, race, day, int(est["est_sec"]))
            record_prediction(user_id, race.id, int(est["est_sec"]), est.get("band_sec"), db, prediction_date=day)
            n += 1
        except Exception:
            _log.warning(
                "record_todays_predictions failed for race %s",
                getattr(race, "id", None),
                exc_info=True,
            )
    return n


BACKFILL_MIN_ROWS = 7


def after_race_write(db, user_id, *, force_from: Optional[date] = None) -> None:
    """Best-effort persist of today's predictions after a race mutation (#1937).

    Also bumps ``data_version`` so derived Performance payloads (hero,
    projection, race list) cannot keep serving a row that was just written.
    After an add/date-change, fills missing history. After a recalibration,
    pass ``force_from`` so later rows are recomputed against the new correction.
    """
    try:
        from backend.services.data_version import bump_data_version

        bump_data_version(db, user_id)
        db.commit()
    except Exception:
        _log.warning("after_race_write data_version bump failed for %s", user_id, exc_info=True)
        try:
            db.rollback()
        except Exception:
            pass
    try:
        record_todays_predictions(db, user_id)
    except Exception:
        _log.warning("after_race_write predictions failed for %s", user_id, exc_info=True)
    try:
        ensure_prediction_history(db, user_id, force_from=force_from)
    except Exception:
        _log.warning("after_race_write history backfill failed for %s", user_id, exc_info=True)
    try:
        from backend.services.v3_load_plan import apply_load_plan

        apply_load_plan(db, user_id, draft_settings=None, persist_settings=False)
        db.commit()
    except Exception:
        _log.warning("after_race_write load plan rebuild failed for %s", user_id, exc_info=True)
        try:
            db.rollback()
        except Exception:
            pass
    # #2234: drop snapshots + race-derived cache rows AFTER the plan is rebuilt.
    from backend.services.race_sync import drop_race_caches

    drop_race_caches(user_id)


def ensure_prediction_history(
    db, user_id, today: Optional[date] = None, *, race_id=None, force_from: Optional[date] = None,
) -> int:
    """Backfill a race when it has too few rows, or after a recalibration."""
    from backend.models import Race, RacePrediction

    day = today or today_bangkok()
    q = db.query(Race).filter(
        Race.user_id == user_id,
        Race.status == "planned",
        Race.race_date >= day,
    )
    if race_id is not None:
        q = q.filter(Race.id == race_id)
    races = q.all()
    written = 0
    for race in races:
        n = (
            db.query(RacePrediction)
            .filter(RacePrediction.user_id == user_id, RacePrediction.race_id == race.id)
            .count()
        )
        earliest = (
            db.query(RacePrediction.prediction_date)
            .filter(RacePrediction.user_id == user_id, RacePrediction.race_id == race.id)
            .order_by(RacePrediction.prediction_date.asc())
            .limit(1)
            .scalar()
        )
        needs = force_from is not None or n < BACKFILL_MIN_ROWS
        if not needs and earliest is not None:
            needs = earliest > day - timedelta(days=60)
        if not needs:
            continue
        written += backfill_race_prediction_history(
            db, user_id, day, race_id=race.id, force_from=force_from,
        )
    return written


def backfill_race_prediction_history(
    db, user_id, today: Optional[date] = None, *, race_id=None, force_from: Optional[date] = None,
) -> int:
    """Fill missing days with the live estimator. Idempotent: existing rows stay
    unless ``force_from`` is set, in which case later rows are recomputed.
    Days with no score snapshot are skipped (dashed gap on the chart)."""
    from backend.models import Race, RacePrediction
    from backend.services.axis_snapshot import snapshot_row_on_or_before
    from backend.services.projection_view import DEFAULT_HISTORY_DAYS, _chart_window_start
    from backend.services.race_finish_estimate import estimate_on

    day = today or today_bangkok()
    q = db.query(Race).filter(
        Race.user_id == user_id,
        Race.status == "planned",
        Race.race_date >= day,
        Race.distance_km.isnot(None),
    )
    if race_id is not None:
        q = q.filter(Race.id == race_id)
    races = q.all()
    if not races:
        return 0
    if force_from is not None:
        del_q = db.query(RacePrediction).filter(
            RacePrediction.user_id == user_id,
            RacePrediction.prediction_date >= force_from,
        )
        if race_id is not None:
            del_q = del_q.filter(RacePrediction.race_id == race_id)
        else:
            del_q = del_q.filter(RacePrediction.race_id.in_([r.id for r in races]))
        del_q.delete(synchronize_session=False)
        db.flush()
    n = 0
    for race in races:
        try:
            start = _chart_window_start(db, user_id, race, day)
        except Exception:
            start = day - timedelta(days=DEFAULT_HISTORY_DAYS)
        existing = {
            r.prediction_date
            for r in db.query(RacePrediction.prediction_date)
            .filter(RacePrediction.race_id == race.id)
            .all()
        }
        skipped = 0
        d = start
        while d <= day:
            if d in existing:
                d += timedelta(days=1)
                continue
            try:
                snap = snapshot_row_on_or_before(db, user_id, d)
                if snap is None:
                    skipped += 1
                    d += timedelta(days=1)
                    continue
                est = estimate_on(db, user_id, race, d)
                if est.get("unavailable") or est.get("est_sec") is None:
                    skipped += 1
                    d += timedelta(days=1)
                    continue
                record_prediction(
                    str(user_id), race.id, int(est["est_sec"]), est.get("band_sec"), db,
                    prediction_date=d,
                )
                existing.add(d)
                n += 1
            except Exception:
                skipped += 1
                _log.warning(
                    "prediction backfill failed for race %s on %s",
                    race.id, d, exc_info=True,
                )
            d += timedelta(days=1)
        if skipped:
            _log.info(
                "prediction backfill skipped %s days without a usable snapshot for race %s",
                skipped, race.id,
            )
    return n


def run_daily_predictions(as_of: Optional[date] = None) -> dict[str, str]:
    """Worker entry: one prediction per planned race per active user (#1937)."""
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import User

    day = as_of or today_bangkok()
    results: dict[str, str] = {}
    with Session(engine) as s:
        users = [r.id for r in s.query(User.id).filter(User.is_active.is_(True)).all()]
    for uid in users:
        try:
            with Session(engine) as s:
                record_todays_predictions(s, uid, day)
            results[str(uid)] = "ok"
        except Exception:
            _log.warning("daily race predictions failed for %s", uid, exc_info=True)
            results[str(uid)] = "error"
    return results


# ── Race history payload (#2267) ─────────────────────────────────────────────

def _fmt_clock(sec: Optional[int]) -> Optional[str]:
    if sec is None:
        return None
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def load_calibration_rows_by_race(user_id, db) -> dict[str, dict]:
    """ONE query: every calibration for the user keyed by race id (no N+1)."""
    from backend.models import RaceCalibration

    rows = db.query(RaceCalibration).filter(RaceCalibration.user_id == user_id).all()
    return {
        str(r.race_id): {
            "race_id": str(r.race_id),
            "race_date": r.race_date,
            "distance_km": float(r.distance_km),
            "correction": float(r.correction),
            "predicted_seconds": r.predicted_seconds,
            "actual_seconds": r.actual_seconds,
            "source": r.source,
            "excluded": bool(r.excluded),
        }
        for r in rows
    }


def history_fields(race, cal: Optional[dict], blend: Optional[dict]) -> dict[str, Any]:
    """Per-finished-race result/estimate/error/weight fields. ``cal`` is the
    race's calibration row (or None), ``blend`` the ``blend_breakdown`` for
    the reference distance (or None)."""
    chip = getattr(race, "actual_time_seconds", None)
    pred = cal["predicted_seconds"] if cal else None
    corr = cal["correction"] if cal else None
    info = ((blend or {}).get("races") or {}).get(str(race.id)) or {}
    return {
        "chip_time_seconds": chip,
        "chip_time": _fmt_clock(chip),
        "estimate_seconds": pred,
        "estimate": _fmt_clock(pred),
        "estimate_source": cal["source"] if cal else None,
        "estimate_error_pct": round((corr - 1.0) * 100.0, 1) if corr is not None else None,
        "calibration_weight": info.get("weight") if cal else None,
        "calibration_used": bool(info.get("used")) if cal else False,
        "calibration_excluded": bool(cal["excluded"]) if cal else False,
        "has_calibration": cal is not None,
        "workout_id": str(getattr(race, "workout_id", None)) if getattr(race, "workout_id", None) else None,
    }


def based_on(races_by_id: dict, cals: dict[str, dict], target_distance_km: Optional[float],
             today: Optional[date] = None) -> Optional[dict]:
    """The 'Based on' payload for an upcoming race estimate: the used races,
    their share of the blend, and the combined correction (as % delta).
    Only races whose role recalibrates feed the estimate (same as
    ``load_calibrations``)."""
    from backend.services.race_roles import recalibrates

    rows = [c for rid, c in cals.items() if rid in races_by_id and recalibrates(races_by_id[rid])]
    bd = blend_breakdown(rows, target_distance_km, today=today)
    items = []
    for rid, info in bd["races"].items():
        if not info["used"]:
            continue
        r = races_by_id[rid]
        items.append({
            "race_id": rid, "name": r.name, "race_date": r.race_date.isoformat(),
            "weight": info["weight"], "share": info["share"],
        })
    items.sort(key=lambda x: -x["share"])
    if not items:
        return None
    return {
        "races": items,
        "correction": bd["correction"],
        "correction_pct": round((bd["correction"] - 1.0) * 100.0, 1),
    }
