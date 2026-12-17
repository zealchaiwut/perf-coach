"""#2235 phone bundle v2: every section equals its web owner (same-number tests). Seeded SQLite, in-process."""
import gzip
import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from backend.services import mobile_bundle as mb
from backend.services import revamp_home as rh
from tests import _sqlite_seed__2128 as seedmod

TODAY = date(2026, 12, 16)
MON = date(2026, 12, 14)
UID = uuid.uuid4()
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _light_home():
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch("backend.services.training_load._tss_rows", return_value={}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        yield


@pytest.fixture()
def db():
    from backend.models import Race, Workout, WorkoutExercise, WorkoutTemplate

    e = seedmod.make_engine()
    e.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-16 08:00:00")
    seedmod.seed(e, UID, MON, n_exercises=3)
    race_wid = uuid.uuid4()
    with Session(e) as s:
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Adda Half Marathon", race_date=date(2026, 12, 13),
                   distance_km=21.1, priority="A", workout_id=race_wid))
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Bangsaen21", race_date=date(2026, 12, 20),
                   distance_km=21.1, priority="A"))
        s.add(Workout(id=race_wid, user_id=UID, workout_date=date(2026, 12, 13), name="Night Run", workout_type="run",
                      tss=90, distance_km=21.1, duration_seconds=6000,
                      start_time=datetime(2026, 12, 13, 13, 30, tzinfo=timezone.utc)))
        s.add(Workout(id=uuid.uuid4(), user_id=UID, workout_date=TODAY, name="Intervals 8 × 2 mins x Incline 3%",
                      workout_type="run", tss=55, distance_km=8, duration_seconds=2700))
        gid = uuid.uuid4()
        s.add(Workout(id=gid, user_id=UID, workout_date=date(2026, 12, 15), name="Gym", workout_type="strength",
                      tss=30, duration_seconds=3000, reviewed_at=datetime(2026, 12, 15, 12, tzinfo=timezone.utc)))
        s.add(WorkoutExercise(id=uuid.uuid4(), workout_id=gid, name="Exercise 001", sets=3, reps=8, weight_kg=40,
                              display_order=0))
        s.add(WorkoutTemplate(id=uuid.uuid4(), user_id=UID, name="Light", exercises=[],
                              session_v2={"schema_version": 2, "kind": "strength", "sections": []}))
        s.commit()
    return e


def _bundle(e):
    with Session(e) as s:
        return mb.build_bundle(s, UID, today=TODAY)


def test_home_kpis_and_review_equal_web_owners(db):  # AC: home kpis + review queue equal the web
    from backend.services.review_queue import review_queue

    b = _bundle(db)
    with Session(db) as s:
        web_home = rh.build_home_v4(s, UID, TODAY)
        web_queue = json.loads(json.dumps(review_queue(s, UID, TODAY), default=str))
    assert b["home"]["kpis"] == json.loads(json.dumps(web_home["kpis"], default=str))
    assert b["review_queue"] == web_queue
    assert b["review"]["count"] == len(web_queue) >= 1


def test_week_equals_week_payload(db):  # AC: week equals the web
    from backend.services.week_view import week_payload

    b = _bundle(db)
    with Session(db) as s:
        web = week_payload(UID, MON, session=s, today=TODAY)
    assert b["week"]["this_week"] == json.loads(json.dumps(web, default=str))
    assert b["week"]["next_week"]["week_start"] == "2026-12-21"


def test_log_rows_equal_training_log_route_query(db):  # AC: log rows equal the web
    from backend.services.training_log import build_training_log

    b = _bundle(db)
    with Session(db) as s:
        web = build_training_log(s, UID, date(2026, 11, 26), TODAY, TODAY, include_plan=True)
    web_rows = {e["id"]: e for wk in web["weeks"] for e in wk["entries"] if e["type"] != "rest"}
    rows = {e["id"]: e for wk in b["log"]["weeks"] for e in wk["entries"]}
    assert rows and set(rows) == set(web_rows)
    for wid, r in rows.items():
        for k in ("tss", "distance_km", "title", "display_name", "type_state", "plan_match"):
            assert r.get(k) == web_rows[wid].get(k)


def test_log_names_race_linked_run_and_type_state(db):  # real data: Adda Half Marathon / Night Run
    b = _bundle(db)
    rows = {e["title"]: e for wk in b["log"]["weeks"] for e in wk["entries"]}
    adda = rows["Night Run"]
    assert adda["display_name"] == "Adda Half Marathon"
    assert adda["type_label"] == "Race"
    intervals = rows["Intervals 8 × 2 mins x Incline 3%"]
    assert intervals["type_state"] == "suggested"
    assert rows["Gym"]["type_state"] == "reviewed"
    assert b["log"]["days"] == 21


def test_session_detail_per_logged_session_no_streams(db):
    b = _bundle(db)
    ids = {e["id"] for wk in b["log"]["weeks"] for e in wk["entries"] if not e.get("row_kind")}
    assert ids <= set(b["session_detail"])
    gym = next(v for v in b["session_detail"].values() if "strength_detail" in v)
    assert "stream" not in json.dumps(gym).lower()


def test_race_day_card_from_race_owners(db):  # Bangsaen21
    from backend.services.race_finish_estimate import estimate_race_finish
    from backend.models import Race

    b = _bundle(db)
    rd = b["race_day"]
    assert rd["race"]["name"] == "Bangsaen21"
    with Session(db) as s:
        race = s.get(Race, uuid.UUID(rd["race"]["id"]))
        est = json.loads(json.dumps(estimate_race_finish(UID, race, today=TODAY, db=s), default=str))
        panel = json.loads(json.dumps(rh.race_plan_panel(s, UID, race, TODAY), default=str))
    assert rd["estimate"] == est
    assert rd["plan"] == panel


def test_gym_section_templates_library_last_numbers(db):
    from backend.services.strength_detail import last_numbers_for

    b = _bundle(db)
    g = b["gym"]
    assert [t["name"] for t in g["templates"]] == ["Light"]
    assert g["library"] and "defaults" in g["library"][0] and "groups" in g["library"][0]
    with Session(db) as s:
        assert g["last_numbers"] == json.loads(json.dumps(last_numbers_for(s, UID, ["Exercise 001"], as_of=TODAY)))
    assert g["last_numbers"]["Exercise 001"]["kg"] == 40
    assert all(s_["session_type"] in ("strength", "plyo", "mobility") for s_ in g["sessions"])


def test_checkin_and_sync_present_and_shape(db):
    b = _bundle(db)
    assert len(b["checkin"]["days"]) == 7
    assert "sync" in b and b["bundle_version"] == 2
    assert set(b["as_of"]) >= {"home", "week", "log", "gym", "checkin", "sync"}


def test_etag_ignores_clock_and_bundle_is_small(db):
    b1, b2 = _bundle(db), _bundle(db)
    assert mb.bundle_etag(b1) == mb.bundle_etag(b2)
    assert len(gzip.compress(json.dumps(b1).encode())) < 250 * 1024


def test_no_formula_in_bundle_module():  # AC: no TSS / CTL / ATL / pace / matching formula
    import re
    from backend.services import training_log  # noqa: F401

    src = (REPO / "backend/services/mobile_bundle.py").read_text()
    for banned in (r"\bctl\b\s*[=+*]", r"\batl\b\s*[=+*]", r"duration_seconds\s*/", r"session_tss\(", r"plan_match_map\("):
        assert not re.search(banned, src), banned
    for gone in ("_recent_runs", "_zone2_week", "build_zone2_week", "def _last_numbers"):
        assert gone not in src


def test_failing_section_degrades_not_500(db):
    with patch.object(mb, "_checkin", side_effect=RuntimeError("boom")):
        b = _bundle(db)
    assert b["checkin"] == {"today": {}, "days": []}
