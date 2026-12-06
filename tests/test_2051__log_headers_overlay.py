"""#2051 AC: Log list headers read from week_view (same totals/day states)."""
from datetime import date
from unittest.mock import MagicMock, patch


def test_overlay_uses_week_view_totals():
    from backend.main import _overlay_week_view

    wv = {"totals": {"done_tss": 345, "planned_tss": 0, "target_tss": 315, "km": 1.0},
          "days": [{"date": "2026-11-30", "state": "done"}, {"date": "2026-12-06", "state": "today"}]}
    with patch("backend.services.week_view.week_view", return_value=wv):
        out = _overlay_week_view(MagicMock(), "u", {"week_start": "2026-11-30", "tss_total": 12.5, "target_tss": 99.0}, date(2026, 12, 6))
    assert out["tss_total"] == 345 and out["target_tss"] == 315
    assert out["day_states"]["2026-11-30"] == "done"


def test_overlay_failure_returns_body_unchanged():
    from backend.main import _overlay_week_view

    with patch("backend.services.week_view.week_view", side_effect=RuntimeError):
        b = {"week_start": "2026-11-30", "tss_total": 5}
        assert _overlay_week_view(MagicMock(), "u", b, date(2026, 12, 6)) == b
