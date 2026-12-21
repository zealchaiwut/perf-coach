"""#2269 AC: bounded query count (no query in a loop) + per-user/day cache."""
import sys
import uuid
from datetime import date, timedelta

sys.path.insert(0, "tests")
from _athlete_profile_helpers import ensure_tables  # noqa: E402
from test_auth_sync_query_count__2176 import _count, seeded  # noqa: F401,E402

PROFILE_MAX = 12


def _seed(eng, n_runs):
    from sqlalchemy.orm import Session
    from backend.models import User, UserPreferences, Workout, WorkoutSplit

    with Session(eng) as s:
        uid = s.query(User).first().id
        s.add(UserPreferences(user_id=uid, ftp_w=297, threshold_pace_seconds_per_km=360,
                              threshold_hr=150, max_hr=180, zone2_hr_min=130, zone2_hr_max=149))
        for i in range(n_runs):
            w = Workout(user_id=uid, workout_date=date.today() - timedelta(days=i), name=f"r{i}",
                        workout_type="run", duration_seconds=3000, distance_km=8, avg_power=240)
            s.add(w)
            s.flush()
            s.add(WorkoutSplit(workout_id=w.id, split_index=1, duration_seconds=600, distance_km=1.5,
                               avg_power=250))
        s.commit()
        return uid


def _profile_queries(eng, uid):
    from sqlalchemy.orm import Session
    from backend.services.athlete_profile import athlete_profile

    with Session(eng) as s:
        _, st = _count(eng, lambda: athlete_profile(s, uid, date.today(), use_cache=False))
    return len(st)


def test_query_count_bounded_and_independent_of_data_size(seeded):
    client, eng = seeded
    ensure_tables(eng, "weekly_check_ins", "summary_cache")
    uid = _seed(eng, 3)
    small = _profile_queries(eng, uid)
    _seed_more(eng, uid)
    large = _profile_queries(eng, uid)
    assert small <= PROFILE_MAX, small
    assert large == small


def _seed_more(eng, uid):
    from sqlalchemy.orm import Session
    from backend.models import Workout, WorkoutSplit

    with Session(eng) as s:
        for i in range(10, 25):
            w = Workout(user_id=uid, workout_date=date.today() - timedelta(days=i), name=f"r{i}",
                        workout_type="run", duration_seconds=3000, distance_km=8, avg_power=240)
            s.add(w)
            s.flush()
            s.add(WorkoutSplit(workout_id=w.id, split_index=1, duration_seconds=600, distance_km=1.5))
        s.commit()


def test_profile_cached_per_user_and_day(seeded):
    from sqlalchemy.orm import Session
    from backend.services import home_cache
    from backend.services.athlete_profile import athlete_profile

    client, eng = seeded
    ensure_tables(eng, "weekly_check_ins", "summary_cache")
    uid = _seed(eng, 1)
    home_cache.invalidate(uid)
    with Session(eng) as s:
        _, first = _count(eng, lambda: athlete_profile(s, uid, date.today()))
        _, second = _count(eng, lambda: athlete_profile(s, uid, date.today()))
    assert len(first) > 0 and len(second) == 0
    home_cache.invalidate(uid)
    with Session(eng) as s:
        _, third = _count(eng, lambda: athlete_profile(s, uid, date.today()))
    assert len(third) > 0
