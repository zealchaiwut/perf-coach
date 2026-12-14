"""#2169: completed_only skips upcoming rows and leaves everything else identical."""
import uuid
from datetime import date, timedelta
from unittest.mock import patch

from sqlalchemy.orm import Session

from backend.services import race_list
from tests import _sqlite_seed__2128 as seedmod

SUN = date(2026, 12, 13)
UID = uuid.uuid4()


def test_completed_only_same_payload_minus_upcoming():
    from backend.models import Race

    e = seedmod.make_engine()
    seedmod.seed(e, UID, SUN - timedelta(days=6), n_exercises=1)
    with Session(e) as s:
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Adda", race_date=SUN, distance_km=10, priority="B"))
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Old", race_date=SUN - timedelta(days=60), distance_km=10,
                   priority="B", status="done", actual_time_seconds=3000))
        s.commit()
        full = race_list.build_race_list(s, UID, SUN)
        with patch.object(race_list, "upcoming_row", side_effect=AssertionError("must not build")):
            lite = race_list.build_race_list(s, UID, SUN, completed_only=True)
    assert full["upcoming"]
    assert lite["upcoming"] == []
    for k in full:
        if k != "upcoming":
            assert lite[k] == full[k], k


def test_focus_teaser_reuses_radar_payload():
    from backend.services import revamp_home as rh

    radar = {"axes": []}
    with patch("backend.services.radar_payload.build_radar", side_effect=AssertionError("recomputed")), \
         patch.object(rh, "next_a_race", return_value=None):
        out = rh.build_focus_teaser(None, UID, SUN, radar)
    assert out["axis"] is None
