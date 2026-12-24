"""#2355 daily check-in checklist: up to 4 items from a fixed list, ticks per day in Habit/HabitLog (section 'checkin').

One owner for the items, auto-ticks, the Calories text and the week of seven states. Nothing about food is stored:
a tick is a tick. Missed days are neutral, never an error state. No maths in JS.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import DailyMetric, Habit, HabitLog, PlannedSession, StrengthSession, UserPreferences, Workout

SECTION = "checkin"
ITEMS = ("exercise", "calories", "protein", "sleep", "no_soda", "vegetables")
LABELS = {"exercise": "Exercise", "calories": "Calories", "protein": "Protein", "sleep": "Sleep",
          "no_soda": "No soda", "vegetables": "Vegetables"}
DEFAULT_ITEMS = ITEMS[:4]
MAX_ITEMS = 4
SLEEP_TICK_HOURS = 7.0
FUEL_SUBTYPES = ("longrun", "long", "tempo", "threshold", "interval", "intervals", "vo2", "quality", "race", "hills", "sharpener")
_SRC = "checkin.%s"
NOTES = {"exercise": "ticks itself when logged", "calories": "to match training", "protein": "every meal",
         "sleep": "7 hours or more", "no_soda": "none today", "vegetables": "with two meals"}


def resolve_items(raw) -> list[str]:
    """Keep known items in the fixed-list order, de-duplicated, at most 4; fall back to the first four."""
    if not isinstance(raw, (list, tuple)):
        return list(DEFAULT_ITEMS)
    seen = [k for k in ITEMS if k in set(raw)]
    return seen[:MAX_ITEMS] if seen else list(DEFAULT_ITEMS)


def validate_items(raw) -> Optional[str]:
    if not isinstance(raw, list) or not raw:
        return "checkin_items must be a non-empty list"
    bad = [x for x in raw if x not in ITEMS]
    if bad:
        return f"Unknown checklist item: {bad[0]}. Choose from {', '.join(ITEMS)}."
    if len(set(raw)) > MAX_ITEMS:
        return f"Pick at most {MAX_ITEMS} checklist items."
    return None


def calories_text(kind: Optional[str], day_load: str, race_tomorrow: bool) -> str:
    """Hold → Ate enough. Lose: long run / quality / race day and the day before a race → Fuel the run; else Small deficit.
    ``day_load`` is long | quality | race | easy | rest."""
    if kind != "Lose":
        return "Ate enough"
    if race_tomorrow or day_load in ("long", "quality", "race"):
        return "Fuel the run"
    return "Small deficit"


def classify_day(subtype: Optional[str], name: Optional[str] = None) -> str:
    s = (subtype or "").lower()
    n = (name or "").lower()
    if s == "race" or n.startswith("race"):
        return "race"
    if s in ("longrun", "long") or "long run" in n:
        return "long"
    if s in FUEL_SUBTYPES:
        return "quality"
    return "easy"


def _day_load(session: Session, user_id, day: date) -> str:
    """Logged session first, else the plan."""
    w = (session.query(Workout).filter(Workout.user_id == user_id, Workout.workout_date == day)
         .order_by(Workout.duration_seconds.desc().nullslast()).all())
    runs = [x for x in w if (x.workout_type or "").lower() == "run"]
    if runs:
        order = {"race": 3, "long": 2, "quality": 1, "easy": 0}
        best = max((classify_day(x.run_subtype, x.name) for x in runs), key=lambda k: order[k])
        longish = any((x.distance_km is not None and float(x.distance_km) >= 15) or (x.duration_seconds or 0) >= 5400 for x in runs)
        return "long" if best == "easy" and longish else best
    if w:
        return "easy"
    ps = (session.query(PlannedSession).filter(PlannedSession.user_id == user_id, PlannedSession.planned_date == day,
                                               PlannedSession.session_type == "run", PlannedSession.status != "draft").all())
    if not ps:
        return "rest"
    order = {"race": 3, "long": 2, "quality": 1, "easy": 0}
    subs = []
    for p in ps:
        st = p.structure if isinstance(p.structure, dict) else {}
        v2 = p.session_v2 if isinstance(p.session_v2, dict) else {}
        subs.append(classify_day(st.get("run_subtype") or v2.get("run_subtype"), p.name))
    return max(subs, key=lambda k: order[k])


def _race_on(session: Session, user_id, day: date) -> bool:
    from backend.models import Race

    return session.query(Race.id).filter(Race.user_id == user_id, Race.race_date == day, Race.status != "abandoned").first() is not None


def _exercised(session: Session, user_id, day: date) -> bool:
    if session.query(Workout.id).filter(Workout.user_id == user_id, Workout.workout_date == day).first():
        return True
    return session.query(StrengthSession.id).filter(StrengthSession.user_id == user_id, StrengthSession.session_date == day).first() is not None


def _exercised_days(session: Session, user_id, days: list[date]) -> set[date]:
    """Days in ``days`` with a workout or strength session: two queries for the whole week, not two per day."""
    lo, hi = min(days), max(days)
    got = {r[0] for r in session.query(Workout.workout_date).filter(
        Workout.user_id == user_id, Workout.workout_date >= lo, Workout.workout_date <= hi).distinct().all()}
    got |= {r[0] for r in session.query(StrengthSession.session_date).filter(
        StrengthSession.user_id == user_id, StrengthSession.session_date >= lo, StrengthSession.session_date <= hi).distinct().all()}
    return got


def ensure_habits(session: Session, user_id, items: list[str]) -> dict[str, Habit]:
    """Idempotent: one Habit per chosen item in section 'checkin'. Never touches other sections."""
    out: dict[str, Habit] = {}
    existing = {h.auto_fill_source: h for h in session.query(Habit).filter(
        Habit.user_id == user_id, Habit.section == SECTION, Habit.is_archived.is_(False)).all()}
    for i, key in enumerate(ITEMS):
        src = _SRC % key
        h = existing.get(src)
        if key not in items:
            continue
        if h is None:
            h = Habit(id=uuid.uuid4(), user_id=user_id, name=f"Check-in · {LABELS[key]}", habit_type="binary",
                      schedule_type="daily", tracking_type="daily_checkmark", auto_fill_source=src, section=SECTION,
                      active=True, is_archived=False, sort_order=100 + i, display_order=100 + i, checklist_role="off")
            try:
                with session.begin_nested():
                    session.add(h)
                    session.flush()
            except IntegrityError:
                h = session.query(Habit).filter(Habit.user_id == user_id, Habit.auto_fill_source == src,
                                                Habit.is_archived.is_(False)).first()
        out[key] = h
    return out


def _ticked(session: Session, habit_ids: list, days: list[date]) -> set[tuple]:
    if not habit_ids:
        return set()
    rows = session.query(HabitLog.habit_id, HabitLog.log_date, HabitLog.value).filter(
        HabitLog.habit_id.in_(habit_ids), HabitLog.log_date.in_(days)).all()
    return {(h, d) for h, d, v in rows if v and float(v) > 0}


def set_tick(session: Session, user_id, key: str, day: date, done: bool) -> None:
    habits = ensure_habits(session, user_id, [key])
    h = habits[key]
    row = session.query(HabitLog).filter(HabitLog.habit_id == h.id, HabitLog.log_date == day).first()
    if done and row is None:
        session.add(HabitLog(habit_id=h.id, user_id=user_id, log_date=day, value=1,
                             log_week_start=day - timedelta(days=day.weekday()), source="manual"))
    elif not done and row is not None:
        session.delete(row)
    session.flush()


def get_items(session: Session, user_id) -> list[str]:
    p = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    return resolve_items(getattr(p, "checkin_items", None))


def checklist_payload(session: Session, user_id, day: date, today: date, *, kind: Optional[str],
                      items: Optional[list[str]] = None) -> dict[str, Any]:
    """Items for ``day`` with their states, plus the week (Mon..Sun) as seven states: done | open | not_done.
    ``kind`` is the weight plan's Hold/Lose for the day (None when the user has no weight plan)."""
    items = items or get_items(session, user_id)
    habits = ensure_habits(session, user_id, items)
    ws = day - timedelta(days=day.weekday())
    week = [ws + timedelta(days=i) for i in range(7)]
    ticks = _ticked(session, [h.id for h in habits.values()], week)
    moved = _exercised_days(session, user_id, week + [day]) if "exercise" in items else set()
    dm = session.query(DailyMetric).filter(DailyMetric.user_id == user_id, DailyMetric.metric_date == day).first()
    sleep_h = None if dm is None or dm.sleep_hours is None else float(dm.sleep_hours)
    load = _day_load(session, user_id, day)
    if _race_on(session, user_id, day):
        load = "race"
    race_tomorrow = _race_on(session, user_id, day + timedelta(days=1))
    out_items = []
    for key in items:
        h = habits[key]
        manual = (h.id, day) in ticks
        auto = False
        if key == "exercise":
            auto = day in moved
        elif key == "sleep":
            auto = sleep_h is not None and sleep_h >= SLEEP_TICK_HOURS
        it = {"key": key, "label": LABELS[key], "done": bool(manual or auto), "auto": bool(auto and not manual),
              "note": NOTES[key], "week": []}
        for d in week:
            ok = (habits[key].id, d) in ticks or (key == "exercise" and d in moved)
            it["week"].append({"date": d.isoformat(), "done": bool(ok), "today": d == day})
        if key == "calories":
            it["text"] = calories_text(kind, load, race_tomorrow) if kind else LABELS[key]
            it["note"] = "to match training" if kind != "Lose" else ("no deficit today" if it["text"] == "Fuel the run" else "easy deficit")
        out_items.append(it)
    states = []
    for d in week:
        done_n = 0
        for key in items:
            ok = (habits[key].id, d) in ticks
            if not ok and key == "exercise":
                ok = d in moved
            done_n += 1 if ok else 0
        if done_n == len(items) and items:
            st = "done"
        elif d == today:
            st = "open"
        else:
            st = "not_done"  # neutral: rendered as an empty dot, never as an error
        states.append({"date": d.isoformat(), "state": st, "done": done_n, "of": len(items)})
    return {"items": out_items, "available": [{"key": k, "label": LABELS[k]} for k in ITEMS], "max_items": MAX_ITEMS,
            "week": states, "day_load": load}
