"""#2348 average_zone_paces against a real (test) database: test user only."""
import uuid
from datetime import date, timedelta

from backend.services import run_derive as rd


# ── average_zone_paces on a real session (test user; db fixture or skip) ────

def test_average_zone_paces_filters_and_threshold():
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import User, Workout, WorkoutSplit
    from backend.services.athlete_profile import build_zones
    try:
        db = Session(engine)
        db.execute(__import__("sqlalchemy").text("select 1"))
    except Exception:
        import pytest; pytest.skip("no database")
    uid = uuid.uuid4()
    try:
        db.add(User(id=uid, name=f"t2348-{uid.hex[:8]}"))
        db.flush()
        today = date.today()

        def run(days, sub, laps):
            w = Workout(user_id=uid, workout_date=today - timedelta(days=days), name="r", workout_type="run",
                        run_subtype=sub)
            db.add(w); db.flush()
            for i, (band, km, sec) in enumerate(laps):
                db.add(WorkoutSplit(workout_id=w.id, split_index=i, distance_km=km, duration_seconds=sec,
                                    intensity_band=band))
        for k in range(3):
            run(2 + k, "easy", [("easy", 5, 2300)])  # 460 s/km
        run(1, "race", [("easy", 5, 1500)])           # excluded
        run(1, "easy", [("steady", 5, 1500)])         # only 1 run, 25 min: below the bar
        run(100, "easy", [("easy", 5, 1500)])         # older than 8 weeks
        db.flush()
        out = rd.average_zone_paces(db, uid, build_zones(297, 360), today)
        assert out["easy"]["pace"] == 460.0 and out["easy"]["runs"] == 3
        assert "steady" not in out
    finally:
        db.rollback(); db.close()
