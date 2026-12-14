"""#2167: a race and a night run on the same day are both listed, in time order. Seeded SQLite, in-process."""
import subprocess
import uuid
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh
from tests import _sqlite_seed__2128 as seedmod

SUN = date(2026, 12, 13)
MON = date(2026, 12, 7)
UID = uuid.uuid4()


@pytest.fixture(autouse=True)
def _no_global_engine_helpers():
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        yield


@pytest.fixture()
def out():
    from backend.models import Race, Workout

    e = seedmod.make_engine()
    e.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-13 08:00:00")
    seedmod.seed(e, UID, MON, n_exercises=3)
    with Session(e) as s:
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Adda", race_date=SUN, distance_km=10, priority="B"))
        # 20:30 Bangkok = 13:30 UTC
        s.add(Workout(id=uuid.uuid4(), user_id=UID, workout_date=SUN, name="Night loop", workout_type="run", tss=40,
                      distance_km=8, duration_seconds=2400, start_time=datetime(2026, 12, 13, 13, 30, tzinfo=timezone.utc)))
        s.commit()
    with Session(e) as s:
        return rh.build_home_v4(s, UID, SUN)


def test_today_lists_race_and_night_run_in_time_order(out):
    today = next(g for g in out["your_days"]["groups"] if g["kind"] == "today")
    names = [i["name"] for i in today["items"]]
    assert "Adda" in names and "Night loop" in names
    assert names.index("Adda") < names.index("Night loop")
    night = next(i for i in today["items"] if i["name"] == "Night loop")
    assert night["start_label"] == "20:30" and night["is_night"] is True
    race = next(i for i in today["items"] if i["kind"] == "race")
    assert race["start_time"] is None and race["race_id"]  # optional field stays optional


def test_week_strip_has_two_chips_for_the_day(out):
    day = next(d for d in out["week_strip"]["days"] if d["date"] == SUN.isoformat())
    kinds = [(s["color"], s["race_id"] is not None) for s in day["sessions"]]
    assert ("race", True) in kinds and len(day["sessions"]) >= 2
    assert day["sessions"][0]["color"] == "race"
    assert any(s["is_night"] and s["workout_id"] for s in day["sessions"])


def test_frontend_same_day_behaviour():
    r = subprocess.run(["node", "tests/frontend/home-v4-same-day.test.mjs"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
