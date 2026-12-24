"""DB helpers for body log read/write."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.models import DailyMetric, WeightEntry
from backend.services.body_log import (
    BODY_LOG_FIELDS,
    seven_day_avg,
    weekly_body_rollup,
    weekly_rate_kg,
)
from backend.services.weekly_rollup import normalize_week_start


def _weight_rows(session: Session, user_id: uuid.UUID, from_d: date, to_d: date) -> list[tuple[date, float]]:
    rows = (
        session.query(WeightEntry.entry_date, WeightEntry.weight_kg)
        .filter(
            WeightEntry.user_id == user_id,
            WeightEntry.entry_date >= from_d,
            WeightEntry.entry_date <= to_d,
        )
        .all()
    )
    out: list[tuple[date, float]] = []
    for d, w in rows:
        if w is not None:
            out.append((d if isinstance(d, date) else date.fromisoformat(str(d)), float(w)))
    return out


def _daily_row(session: Session, user_id: uuid.UUID, metric_date: date) -> Optional[DailyMetric]:
    return (
        session.query(DailyMetric)
        .filter(DailyMetric.user_id == user_id, DailyMetric.metric_date == metric_date)
        .first()
    )


def _weight_for_date(session: Session, user_id: uuid.UUID, metric_date: date) -> Optional[float]:
    row = (
        session.query(WeightEntry)
        .filter(
            WeightEntry.user_id == user_id,
            WeightEntry.entry_date == metric_date,
            WeightEntry.entry_time.is_(None),
        )
        .first()
    )
    if row is None:
        any_row = (
            session.query(WeightEntry)
            .filter(WeightEntry.user_id == user_id, WeightEntry.entry_date == metric_date)
            .order_by(WeightEntry.created_at.desc())
            .first()
        )
        row = any_row
    return round(float(row.weight_kg), 2) if row else None


def _rise_reason(session: Session, user_id, day: date) -> Optional[str]:
    """What explains a one-day rise: a long run, a hard day or travel the day before (or that day)."""
    from backend.services import checkin_checklist as cc

    for d in (day - timedelta(days=1), day):
        load = cc._day_load(session, user_id, d)
        if load == "long":
            return "a long run"
        if load in ("quality", "race"):
            return "a hard day"
    from backend.services.v3_load_plan import weekly_target  # travel = a blocked phase on the week
    wt = weekly_target(session, user_id, day - timedelta(days=day.weekday()))
    if wt and wt.get("phase") == "blocked":
        return "travel"
    return None


def plan_and_checklist(session: Session, user_id: uuid.UUID, metric_date: date, today: date, wrows) -> dict[str, Any]:
    """#2355: weight plan (None when the user has no long goal), next step, one-line message and the checklist."""
    from backend.services import checkin_checklist as cc
    from backend.services import weight_plan as wp

    plan = None
    try:
        plan = wp.weight_plan_payload(session, user_id, today)
    except Exception:  # the plan is optional; the check-in must still open
        plan = None
    kind = None
    target = None
    if plan:
        day_iso = metric_date.isoformat()
        cur = next((p for p in plan["phases"] if p["start"] <= day_iso <= p["end"]), None)
        kind = (cur or {}).get("kind")
        target = (cur or {}).get("target_kg")
    byd = {d: w for d, w in wrows}
    avg = seven_day_avg(wrows, metric_date)
    prev = seven_day_avg(wrows, metric_date - timedelta(days=7))
    msg = None
    if plan:
        reason = None
        t, y = byd.get(metric_date), byd.get(metric_date - timedelta(days=1))
        if t is not None and y is not None and t - y >= wp.RISE_EXPLAIN_KG:
            reason = _rise_reason(session, user_id, metric_date)
        msg = wp.plan_message(avg_7d=avg, prev_avg_7d=prev, today_kg=t, yesterday_kg=y, kind=kind,
                              target_kg=target, speed=plan["speed_kg_wk"], explain=reason)
    checklist = cc.checklist_payload(session, user_id, metric_date, today, kind=kind)
    view = wp.card_view(plan, wrows, today, seven_day_avg)
    view["avg_7d_kg"] = avg
    view["done_count"] = sum(1 for i in checklist["items"] if i["done"])
    view["item_count"] = len(checklist["items"])
    return {"weight_plan": plan, "next_step": (plan or {}).get("next_step"), "message": msg,
            "checklist": checklist, "card_view": view}


def body_log_day_payload(session: Session, user_id: uuid.UUID, metric_date: date) -> dict[str, Any]:
    from backend.utils.time import today_bangkok

    dm = _daily_row(session, user_id, metric_date)
    lookback_start = metric_date - timedelta(days=120)
    wrows = _weight_rows(session, user_id, lookback_start, metric_date)
    extra = plan_and_checklist(session, user_id, metric_date, today_bangkok(), wrows)
    return {
        **extra,
        "date": metric_date.isoformat(),
        "weight_kg": _weight_for_date(session, user_id, metric_date),
        "feet": dm.feet if dm else None,
        "steps": dm.steps if dm else None,
        "steps_source": dm.steps_source if dm else None,
        "fields": BODY_LOG_FIELDS,
        "stats": {
            "seven_day_avg_kg": seven_day_avg(wrows, metric_date),
            "weekly_rate_kg": weekly_rate_kg(wrows, metric_date),
        },
    }


def patch_body_log(
    session: Session,
    user_id: uuid.UUID,
    metric_date: date,
    *,
    weight_kg: Optional[float] = None,
    lunch_rule: Optional[bool] = None,
    feet: Optional[int] = None,
    steps: Optional[int] = None,
    ticks: Optional[dict[str, bool]] = None,
    checkin_items: Optional[list[str]] = None,
    weight_plan_speed_kg_wk: Optional[float] = None,
) -> dict[str, Any]:
    from backend.models import UserPreferences
    from backend.services import checkin_checklist as cc

    if checkin_items is not None or weight_plan_speed_kg_wk is not None:
        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
        if prefs is None:
            prefs = UserPreferences(user_id=user_id)
            session.add(prefs)
        if checkin_items is not None:
            prefs.checkin_items = cc.resolve_items(checkin_items)
        if weight_plan_speed_kg_wk is not None:
            prefs.weight_plan_speed_kg_wk = weight_plan_speed_kg_wk
        session.flush()
    for key, done in (ticks or {}).items():
        cc.set_tick(session, user_id, key, metric_date, bool(done))
    if weight_kg is not None:
        stmt = (
            pg_insert(WeightEntry)
            .values(
                user_id=user_id,
                entry_date=metric_date,
                entry_time=None,
                weight_kg=weight_kg,
                source="manual",
            )
            .on_conflict_do_update(
                index_elements=["user_id", "entry_date"],
                index_where=WeightEntry.entry_time.is_(None),
                set_={
                    "weight_kg": weight_kg,
                    "updated_at": datetime.now(timezone.utc),
                },
            )
        )
        session.execute(stmt)

    patch_fields: dict[str, Any] = {}
    if lunch_rule is not None:
        patch_fields["lunch_rule"] = lunch_rule
    if feet is not None:
        patch_fields["feet"] = feet
    if steps is not None:
        patch_fields["steps"] = steps
        patch_fields["steps_source"] = "manual"

    if patch_fields:
        patch_fields["updated_at"] = datetime.now(timezone.utc)
        stmt = (
            pg_insert(DailyMetric)
            .values(user_id=user_id, metric_date=metric_date, **patch_fields)
            .on_conflict_do_update(
                index_elements=["user_id", "metric_date"],
                set_=patch_fields,
            )
        )
        session.execute(stmt)

    session.commit()
    return body_log_day_payload(session, user_id, metric_date)


def body_log_week_rollup(session: Session, user_id: uuid.UUID, week_start: date) -> dict[str, Any]:
    ws = normalize_week_start(week_start)
    we = ws + timedelta(days=6)
    dm_rows = (
        session.query(DailyMetric)
        .filter(
            DailyMetric.user_id == user_id,
            DailyMetric.metric_date >= ws,
            DailyMetric.metric_date <= we,
        )
        .all()
    )
    steps: dict[date, Optional[int]] = {r.metric_date: r.steps for r in dm_rows}
    feet: dict[date, Optional[int]] = {r.metric_date: r.feet for r in dm_rows}
    return weekly_body_rollup(
        week_start=ws,
        week_end=we,
        steps_by_date=steps,
        feet_by_date=feet,
    )


def body_log_recent_days(session: Session, user_id: uuid.UUID, today: date, days: int = 7) -> list[dict[str, Any]]:
    """Daily basics (weight, feet, steps) for the last ``days`` days, newest first. Two queries."""
    start = today - timedelta(days=days - 1)
    weights: dict[date, float] = {}
    for d, w in sorted(_weight_rows(session, user_id, start, today), key=lambda r: r[0]):
        weights[d] = round(w, 2)
    dm = {
        r.metric_date: r
        for r in session.query(DailyMetric)
        .filter(DailyMetric.user_id == user_id, DailyMetric.metric_date >= start, DailyMetric.metric_date <= today)
        .all()
    }
    out = []
    for i in range(days):
        d = today - timedelta(days=i)
        row = dm.get(d)
        out.append({
            "date": d.isoformat(),
            "weight_kg": weights.get(d),
            "feet": row.feet if row else None,
            "steps": row.steps if row else None,
        })
    return out
