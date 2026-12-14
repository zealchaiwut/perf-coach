"""#2165: Home v4 on a race day. Seeded SQLite, in-process only."""
import uuid
from datetime import date, timedelta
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
    """Helpers that open their own session on the global (Postgres) engine are out of scope here."""
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        yield


@pytest.fixture()
def eng():
    from backend.models import PlannedSession, Race

    e = seedmod.make_engine()
    # StaticPool: one shared connection that already exists, so register now() on it directly
    e.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-13 08:00:00")
    seedmod.seed(e, UID, MON, n_exercises=3)
    with Session(e) as s:
        s.add(Race(id=uuid.uuid4(), user_id=UID, name="Adda", race_date=SUN, distance_km=10, priority="B"))
        s.add(PlannedSession(id=uuid.uuid4(), user_id=UID, planned_date=SUN, session_type="strength", name="Core",
                             status="planned", structure={}, plan_source="coach"))
        s.commit()
    return e


def test_race_today_fills_checkin_and_your_days(eng):
    with Session(eng) as s:
        out = rh.build_home_v4(s, UID, SUN)
    # other sections may fail on SQLite (Postgres-only SQL); these two are the #2165 crashes
    assert "checkin" not in out["errors"] and "your_days" not in out["errors"], out["errors"]
    assert out["checkin"]["daily_basics"]
    groups = out["your_days"]["groups"]
    assert groups
    today = next(g for g in groups if g["kind"] == "today")
    assert any(i["kind"] == "race" for i in today["items"])
    assert any(i["name"] == "Core" for i in today["items"])  # every other item stays listed


def _board(eng, race_first: bool):
    from backend.services.week_view import week_payload

    with Session(eng) as s:
        board = week_payload(UID, MON, session=s, today=SUN)
        day = next(d for d in board["days"] if d["date"] == SUN.isoformat())
        day["items"].sort(key=lambda i: (i.get("kind") == "race") != race_first)
        return s, board


def test_race_hero_state_is_not_a_planned_lookup(eng):
    s, board = _board(eng, race_first=True)
    with s:
        hero = rh.build_today_hero(s, UID, SUN, board=board)
    assert hero["state"] == "race"
    assert hero["session"]["name"] == "Adda"
    assert hero["race_link"].startswith("/v2/performance?tab=season")
    assert hero["extra_items_count"] == 1


def test_race_as_secondary_item_does_not_crash_hero(eng):
    s, board = _board(eng, race_first=False)
    with s:
        hero = rh.build_today_hero(s, UID, SUN, board=board)
    assert hero["state"] == "planned" and hero["session"]["name"] == "Core"


def test_forced_section_failure_listed_in_errors(eng):
    with Session(eng) as s, patch.object(rh, "_v4_run_mix", side_effect=RuntimeError("boom")):
        out = rh.build_home_v4(s, UID, SUN)
    assert "run_mix" in out["errors"]
    assert "errors" in rh.HOME_V4_SECTIONS


def test_weekly_checkin_endpoint_with_race_in_week(eng, as_user):
    from fastapi.testclient import TestClient
    from backend.main import app

    as_user(UID)
    with patch("backend.routers.performance_axes.engine", eng), patch("backend.utils.time.today_bangkok", return_value=SUN), \
            patch("backend.routers.performance_axes.Session", Session):
        r = TestClient(app).get("/api/weekly-check-in")
    assert r.status_code == 200, r.text


def test_json_formatter_keeps_traceback():
    import json
    import logging
    import sys
    from backend.utils.log import _JsonFormatter

    try:
        raise ValueError("x")
    except ValueError:
        rec = logging.LogRecord("perf_coach.home_v4", logging.WARNING, __file__, 1, "home_v4 section=a failed", None, sys.exc_info())
    assert "ValueError" in json.loads(_JsonFormatter().format(rec))["exc_info"]


def test_frontend_error_state_renders_could_not_load():
    import subprocess
    r = subprocess.run(["node", "tests/frontend/home-v4-errors-2165.test.mjs"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
