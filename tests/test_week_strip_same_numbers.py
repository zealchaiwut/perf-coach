"""#2279 The strip's weeks are slices of the Season overview's weeks: same numbers, no second source."""
from datetime import date, timedelta

from backend.services.season_overview import strip_from_overview

WEEKS = [{"week_start": (date(2027, 1, 4) + timedelta(weeks=i)).isoformat(), "training_tss": 200 + i, "race_tss": 0, "done_tss": 150 + i}
         for i in range(12)]
OV = {"today": "2027-01-20", "weeks": WEEKS}
OPEN = {"week_start": "2027-01-18", "days": []}


def test_window_is_two_back_viewed_four_ahead():
    s = strip_from_overview(OV, date(2027, 1, 18), OPEN)
    starts = [w["week_start"] for w in s["weeks"]]
    assert starts == ["2027-01-04", "2027-01-11", "2027-01-18", "2027-01-25", "2027-02-01", "2027-02-08", "2027-02-15"]


def test_numbers_equal_season_chart_weeks():
    s = strip_from_overview(OV, date(2027, 1, 18), OPEN)
    by = {w["week_start"]: w for w in WEEKS}
    for w in s["weeks"]:
        for k in ("training_tss", "race_tss", "done_tss"):
            assert w[k] == by[w["week_start"]][k]


def test_window_clamps_at_start_of_plan():
    s = strip_from_overview(OV, date(2027, 1, 4), OPEN)
    assert [w["week_start"] for w in s["weeks"]][0] == "2027-01-04" and len(s["weeks"]) == 5


def test_strip_endpoint_requires_session():
    from fastapi.testclient import TestClient

    from backend.main import app

    assert TestClient(app).get("/api/v2/season/strip?week=2027-01-18").status_code == 401
