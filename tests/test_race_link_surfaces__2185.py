"""#2185 Update 1: Home / Log / Season read the linked race's name, type, result and RPE suggestion
from the same owner as Week. Seeded SQLite, in-process, no HTTP."""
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


@pytest.fixture()
def seeded():
    from backend.models import Race, Workout
    from backend.services.race_roles import auto_link_races

    e = seedmod.make_engine()
    e.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-13 12:00:00")
    seedmod.seed(e, UID, MON, n_exercises=3)
    ids = {}
    with Session(e) as s:
        r = Race(id=uuid.uuid4(), user_id=UID, name="Adda Half Marathon", race_date=SUN, distance_km=21.1,
                 priority="A", race_type="race", planned_rpe=7)
        long_ = Workout(id=uuid.uuid4(), user_id=UID, workout_date=SUN, name="Night Run", workout_type="run", tss=148,
                        distance_km=21.7, duration_seconds=8760, start_time=datetime(2026, 12, 13, 1, 0, tzinfo=timezone.utc))
        short = Workout(id=uuid.uuid4(), user_id=UID, workout_date=SUN, name="Cooldown", workout_type="run", tss=10,
                        distance_km=3.0, duration_seconds=1200, start_time=datetime(2026, 12, 13, 5, 0, tzinfo=timezone.utc))
        s.add_all([r, long_, short])
        s.commit()
        ids = {"race": str(r.id), "long": str(long_.id), "short": str(short.id)}
        linked = auto_link_races(s, UID)
        s.commit()
        assert [(a.name, b.name) for a, b in linked] == [("Adda Half Marathon", "Night Run")]
    return e, ids


def _build(e):
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        with Session(e) as s:
            return rh.build_home_v4(s, UID, SUN)


def test_home_days_and_strip_show_week_card_name_type_result(seeded):
    e, ids = seeded
    out = _build(e)
    today = next(g for g in out["your_days"]["groups"] if g["kind"] == "today")
    it = next(i for i in today["items"] if i.get("workout_id") == ids["long"])
    assert it["name"] == "Adda Half Marathon" and it["subtitle"] == "Night Run"
    assert it["type_label"] == "Race" and it["result_label"].startswith("2:26:00")
    assert it["rpe_suggested"] is True and it["suggested_rpe"] == 7
    day = next(d for d in out["week_strip"]["days"] if d["date"] == SUN.isoformat())
    s = next(x for x in day["sessions"] if x["workout_id"] == ids["long"])
    assert s["label"].startswith("Adda Half Marathon") and s["subtitle"] == "Night Run" and s["color"] == "race"
    assert s["result_label"].startswith("2:26:00")
    short = next(x for x in day["sessions"] if x["workout_id"] == ids["short"])
    assert short["color"] != "race" and short["subtitle"] is None  # the shorter run stays a plain session


def test_season_completed_row_reads_the_saved_link(seeded):
    from backend.models import Race
    from backend.services.race_list import completed_row, needs_result_row

    e, ids = seeded
    with Session(e) as s:
        r = s.get(Race, uuid.UUID(ids["race"]))
        assert r.actual_time_seconds == 8760
        row = completed_row(r, [])  # even with no date/distance candidates
        assert row["workout_id"] == ids["long"] and row["chip_time_sec"] == 8760 and row["result_sec"] == 8760
        r.actual_time_seconds = None
        nr = needs_result_row(r, [s.get(type(s.query(__import__("backend.models", fromlist=["Workout"]).Workout).first()), uuid.UUID(ids["long"]))])
        assert nr["suggested_actual"]["workout_id"] == ids["long"] and nr["suggested_actual"]["moving_seconds"] == 8760
        s.rollback()


def test_review_queue_payload_carries_suggestion(seeded):
    from backend.services.review_queue import review_queue

    e, ids = seeded
    with Session(e) as s:
        rows = review_queue(s, UID, SUN)
    it = next(r for r in rows if r["id"] == ids["long"])
    assert it["name_display"] == "Adda Half Marathon" and it["subtitle"] == "Night Run"
    assert it["rpe_suggested"] is True and it["suggested_rpe"] == 7
