"""#2051 AC: Log list headers read from week_view; old week builders are gone."""
import inspect
import uuid
from datetime import date
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend.auth import resolve_user
from backend.main import app
from backend.models import User

UID = uuid.uuid4()


def test_log_header_is_week_view_payload():
    """Sun 6 Dec: 30 Nov-6 Dec, done TSS 345, target 315, same day states."""
    wv = {
        "week_start": "2026-11-30",
        "tss_total": 345,
        "totals": {"done_tss": 345, "planned_tss": 0, "target_tss": 315, "km": 1.0},
        "day_states": {"2026-11-30": "missed", "2026-12-06": "done"},
        "days": [],
    }
    sess = MagicMock()
    sess.__enter__.return_value = sess
    app.dependency_overrides[resolve_user] = lambda: User(id=UID, name="t")
    try:
        with patch("backend.main.Session", return_value=sess), \
             patch("backend.services.log_etag.range_etag", return_value='"x"'), \
             patch("backend.services.week_view.week_view", return_value=wv):
            r = TestClient(app).get("/api/weekly-rollup?week_start=2026-12-06")
    finally:
        app.dependency_overrides.pop(resolve_user, None)
    assert r.status_code == 200
    b = r.json()
    assert b["week_start"] == "2026-11-30"
    assert b["totals"]["done_tss"] == 345 and b["totals"]["target_tss"] == 315
    assert b["day_states"]["2026-12-06"] == "done"


def test_other_week_builders_deleted():
    import backend.main as m
    import backend.services.weekly_rollup as wr

    assert not hasattr(wr, "weekly_rollup") and not hasattr(wr, "weekly_rollups")
    assert not hasattr(m, "_build_training_week_block")
    assert not hasattr(m, "_overlay_week_view")


def test_log_calendar_grid_reads_week_view():
    from backend.services import training_month

    assert "week_view" in inspect.getsource(training_month)
    assert "weekly_rollup(" not in inspect.getsource(training_month)
