"""#2234 — server-owned load-plan recompute, cache drop and dependent cleanup for race writes."""
from __future__ import annotations

import uuid
from typing import Any

from backend.utils.log import get_logger

_log = get_logger(__name__)

RACE_DERIVED_PREFIXES = ("derived:race_list:", "derived:projection:", "derived:race_estimate:")


def drop_race_caches(user_id: uuid.UUID) -> None:
    """Drop Home/Season/Performance snapshots and race-derived cache rows. Best effort."""
    from sqlalchemy import or_
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import SummaryCache
    from backend.services import home_cache
    from backend.services import summary_cache_store as store

    try:
        home_cache.invalidate(user_id)
        home_cache.snapshot_drop(user_id)
    except Exception:
        _log.warning("race snapshot drop failed for %s", user_id, exc_info=True)
    try:
        with Session(engine) as s:
            s.query(SummaryCache).filter(
                SummaryCache.user_id == user_id,
                or_(*[SummaryCache.cache_key.like(p + "%") for p in RACE_DERIVED_PREFIXES]),
            ).delete(synchronize_session=False)
            s.commit()
        for k in [k for k in store._SUMMARY_CACHE if k[0] == str(user_id) and k[1].startswith(RACE_DERIVED_PREFIXES)]:
            store._SUMMARY_CACHE.pop(k, None)
    except Exception:
        _log.warning("race derived cache drop failed for %s", user_id, exc_info=True)


def delete_race_dependents(db, user_id: uuid.UUID, race_id: uuid.UUID) -> None:
    """Explicitly remove rows hanging off a race (works with or without ON DELETE CASCADE)."""
    from backend.models import RaceCalibration, RaceCheckpoint, RacePrediction, RevampLoadSettings

    db.query(RacePrediction).filter(RacePrediction.race_id == race_id).delete(synchronize_session=False)
    db.query(RaceCheckpoint).filter(RaceCheckpoint.race_id == race_id).delete(synchronize_session=False)
    db.query(RaceCalibration).filter(RaceCalibration.race_id == race_id).delete(synchronize_session=False)
    db.query(RevampLoadSettings).filter(
        RevampLoadSettings.user_id == user_id, RevampLoadSettings.a_race_id == race_id
    ).update({RevampLoadSettings.a_race_id: None}, synchronize_session=False)


def recompute_load_plan(db, user_id: uuid.UUID) -> dict[str, Any]:
    from backend.services.v3_load_plan import apply_load_plan

    return apply_load_plan(db, user_id, draft_settings=None, persist_settings=False)


def plan_mismatches(db, user_id: uuid.UUID) -> list[dict[str, Any]]:
    """Weeks where the persisted ``load_plan_weeks`` differ from a fresh plan (race_tss / target_tss)."""
    from backend.models import LoadPlanWeek
    from backend.services.v3_load_plan import plan_from_user

    fresh = {w["week_start"]: w for w in plan_from_user(db, user_id).get("weeks") or []}
    out = []
    for row in db.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == user_id).all():
        w = fresh.get(row.week_start)
        if w is None:
            continue  # past/out-of-horizon weeks are frozen on purpose
        old_r, new_r = float(row.race_tss or 0), float(w["race_tss"] or 0)
        old_t, new_t = float(row.target_tss or 0), float(w["target_tss"] or 0)
        if abs(old_r - new_r) > 0.5 or abs(old_t - new_t) > 0.5:
            out.append({"week_start": row.week_start, "race_tss": (old_r, new_r), "target_tss": (old_t, new_t)})
    return out


def check_all_users(db) -> dict[str, list[dict[str, Any]]]:
    """Nightly consistency check; logs a warning per mismatching user, never raises."""
    from backend.models import User

    found: dict[str, list[dict[str, Any]]] = {}
    for (uid,) in db.query(User.id).filter(User.is_active.is_(True)).all():
        try:
            mm = plan_mismatches(db, uid)
        except Exception:
            _log.warning("load plan consistency check failed for %s", uid, exc_info=True)
            continue
        if mm:
            found[str(uid)] = mm
            _log.warning(
                "load_plan MISMATCH user=%s weeks=%s — run scripts/recompute_load_plan.py --user-id %s",
                uid, [(m["week_start"].isoformat(), m["race_tss"]) for m in mm], uid,
            )
    return found
