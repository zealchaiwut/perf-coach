#!/usr/bin/env python3
"""Seed the UAT test athlete used by Lookout screenshot capture (#2068).

Creates/refreshes user ``lookout-test`` (the account ``POST /auth/test-login``
logs in) with synthetic data only:
  - ~12 weeks of runs, each backed by a Strava AND a Stryd activity (linked
    duplicates, as reconcile produces)
  - planned sessions for the current week, a target race, weight entries, PRs

Idempotent: ids are deterministic and the athlete's rows are replaced on every
run, with all dates relative to today -- re-running refreshes dates and leaves
row counts unchanged.

Refuses to run unless APP_ENV=uat.

Usage (on UAT):  APP_ENV=uat ENVIRONMENT=uat python scripts/seed_uat_test_athlete.py
"""
import os
import random
import sys
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ATHLETE_NAME = "lookout-test"  # keep in sync with backend.routers.test_login
WEEKS = 12
_NS = uuid.UUID("20680000-0000-4000-8000-000000002068")

# weekday -> (name, subtype, minutes, tss, km); None = rest
WEEK = {
    0: None,
    1: ("Intervals", "intervals", 52, 78, 10.5),
    2: ("Easy run", "easy", 45, 42, 8.0),
    3: ("Tempo", "tempo", 55, 72, 11.0),
    4: None,
    5: ("Long run", "long", 105, 118, 21.0),
    6: ("Recovery jog", "easy", 35, 28, 6.0),
}
HR = {"easy": 138, "long": 146, "tempo": 162, "intervals": 168}


def _id(*parts) -> uuid.UUID:
    return uuid.uuid5(_NS, "/".join(str(p) for p in parts))


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def is_uat() -> bool:
    return os.getenv("APP_ENV", "").strip().lower() == "uat"


def build_run_specs(today: date) -> list[dict]:
    """Deterministic run specs for the last WEEKS weeks up to yesterday."""
    rng = random.Random(2068)
    start = _monday(today) - timedelta(weeks=WEEKS - 1)
    out = []
    for i in range((today - start).days):  # excludes today
        d = start + timedelta(days=i)
        spec = WEEK[d.weekday()]
        f = rng.uniform(0.94, 1.06)  # always drawn: keeps the sequence stable
        if spec is None:
            continue
        name, sub, mins, tss, km = spec
        out.append({
            "date": d, "name": name, "sub": sub,
            "dur": int(mins * 60 * f), "tss": round(tss * f, 1),
            "km": round(km * f, 2),
            "hr": HR[sub] + rng.randint(-3, 3),
        })
    return out


def seed(session, today: date) -> dict:
    from sqlalchemy import delete, select
    from backend.models import (
        PersonalRecord, PlannedSession, Race, StravaActivity, StrydActivity,
        User, WeightEntry, Workout,
    )

    user = session.execute(select(User).where(User.name == ATHLETE_NAME)).scalar_one_or_none()
    if user is None:
        user = User(
            id=_id("user"), name=ATHLETE_NAME, email=f"{ATHLETE_NAME}@mock.invalid",
            is_admin=False, is_active=True, height_cm=178, birth_date=date(1989, 4, 12),
            created_at=datetime.now(timezone.utc),
        )
        session.add(user)
        session.flush()
    uid = user.id

    # Replace this athlete's synthetic rows (workouts first: FKs to activities/races).
    for model in (PlannedSession, Race, Workout, StravaActivity, StrydActivity,
                  WeightEntry, PersonalRecord):
        session.execute(delete(model).where(model.user_id == uid))
    session.flush()

    runs = build_run_specs(today)
    strava, stryd, workouts = [], [], []
    for r in runs:
        d = r["date"]
        start = datetime.combine(d, time(6, 15), tzinfo=timezone(timedelta(hours=7)))
        key = d.isoformat()
        sid, yid, wid = _id("strava", key), _id("stryd", key), _id("workout", key)
        pace = r["dur"] / r["km"]
        strava.append(StravaActivity(
            id=sid, user_id=uid, strava_activity_id=2068_000_000 + d.toordinal(),
            start_time=start, activity_type="Run", name=r["name"],
            distance_km=r["km"], duration_seconds=r["dur"], elapsed_time_seconds=r["dur"] + 40,
            avg_hr=r["hr"], max_hr=r["hr"] + 15, elevation_m=60, avg_power_w=255,
            device_name="Synthetic", is_stryd_synced=True, raw_payload={"synthetic": True},
        ))
        stryd.append(StrydActivity(
            id=yid, user_id=uid, stryd_activity_id=f"uat-seed-{key}",
            start_time=start + timedelta(seconds=20), name=r["name"],
            distance_km=r["km"], duration_seconds=r["dur"], avg_power_w=255,
            avg_hr=r["hr"], tss=int(r["tss"]), raw_payload={"synthetic": True},
        ))
        workouts.append(Workout(
            id=wid, user_id=uid, workout_date=d, name=r["name"], workout_type="run",
            run_subtype=r["sub"], tss=r["tss"], tss_source="hr", tss_method="hr",
            source="strava,stryd", distance_km=r["km"], duration_seconds=r["dur"],
            avg_hr=r["hr"], max_hr=r["hr"] + 15, elevation_m=60, avg_power=255,
            start_time=start, strava_activity_pk=sid, stryd_activity_pk=yid,
            created_at=datetime.combine(d, time(7, 30)),
            updated_at=datetime.combine(d, time(7, 30)),
        ))
        _ = pace
    session.add_all(strava + stryd)
    session.flush()
    session.add_all(workouts)

    # Planned sessions: every day of the current week (rest days included).
    mon = _monday(today)
    planned = []
    for wd in range(7):
        d = mon + timedelta(days=wd)
        spec = WEEK[wd]
        if spec is None:
            planned.append(PlannedSession(
                id=_id("plan", d), user_id=uid, planned_date=d, session_type="rest",
                name="Rest", plan_source="mine", status="planned"))
            continue
        name, sub, mins, _tss, km = spec
        planned.append(PlannedSession(
            id=_id("plan", d), user_id=uid, planned_date=d, session_type="run",
            name=name, plan_source="mine", status="planned",
            structure={"blocks": [{"kind": sub, "minutes": mins, "distance_km": km}]},
        ))
    session.add_all(planned)

    # Target race ~10 weeks out (half marathon) with goal time -> estimate.
    session.add(Race(
        id=_id("race"), user_id=uid, name="Synthetic Half Marathon",
        race_date=today + timedelta(weeks=10), distance_km=21.0975,
        goal_time_seconds=5700, goal_pace_seconds_per_km=270,
        priority="A", status="planned", race_type="race", role="a_race",
    ))

    rng = random.Random(20682)
    weights = []
    for i in range(0, 90):
        d = today - timedelta(days=i)
        if d.weekday() not in (0, 3, 5):
            continue
        weights.append(WeightEntry(
            id=_id("weight", d), user_id=uid, entry_date=d, entry_time=time(6, 40),
            weight_kg=round(79.4 - (90 - i) * 0.03 + rng.uniform(-0.4, 0.4), 2),
            source="manual",
        ))
    session.add_all(weights)

    prs = [
        ("half_marathon", "Half Marathon", "time", 5880, 120),
        ("10k", "10K", "time", 2580, 50),
        ("squat_1rm", "Squat 1RM", "weight", 110, 200),
    ]
    session.add_all(PersonalRecord(
        id=_id("pr", k), user_id=uid, track_key=k, track_name=n, track_type=t,
        value_numeric=v, achieved_on=today - timedelta(days=ago), source="manual",
    ) for k, n, t, v, ago in prs)
    session.commit()
    return {"user": 1, "workouts": len(workouts), "strava": len(strava),
            "stryd": len(stryd), "planned_sessions": len(planned), "races": 1,
            "weights": len(weights), "personal_records": len(prs)}


def main() -> int:
    if not is_uat():
        print("refusing to run: APP_ENV is not 'uat'", file=sys.stderr)
        return 1
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.utils.time import today_bangkok

    with Session(engine) as s:
        counts = seed(s, today_bangkok())
    print(f"seeded {ATHLETE_NAME}: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
