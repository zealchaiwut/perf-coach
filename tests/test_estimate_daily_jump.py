"""Day-over-day race estimate jump annotation and warning guard."""
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.services.race_finish_estimate import (
    DAILY_JUMP_WARN_SEC,
    estimate_move_from_history,
    warn_if_daily_estimate_jump,
)


def test_estimate_move_skips_near_days_and_reports_origin():
    today = date(2026, 12, 1)
    history = [
        (date(2026, 11, 30), 4 * 3600 + 14 * 60 + 42),
        (date(2026, 11, 29), 4 * 3600 + 27 * 60 + 54),
        (date(2026, 11, 27), 4 * 3600 + 30 * 60 + 29),
    ]
    current = 4 * 3600 + 14 * 60 + 53
    move = estimate_move_from_history(history, current, today)
    assert move is not None
    assert move["since"] == "2026-11-29"
    assert move["from_sec"] == 4 * 3600 + 27 * 60 + 54
    assert move["delta_sec"] == current - move["from_sec"]
    assert abs(move["delta_sec"]) == 13 * 60 + 1


def test_estimate_move_ignores_shifts_under_five_minutes():
    today = date(2026, 12, 1)
    history = [(date(2026, 11, 30), 4 * 3600 + 14 * 60)]
    assert estimate_move_from_history(history, 4 * 3600 + 16 * 60, today) is None


def test_daily_jump_warns_without_new_race_or_recal(caplog):
    db = MagicMock()
    prev = SimpleNamespace(predicted_seconds=4 * 3600 + 27 * 60 + 54, prediction_date=date(2026, 11, 29))
    calls = {"n": 0}

    def q(_model):
        calls["n"] += 1
        m = MagicMock()
        if calls["n"] == 1:
            m.filter.return_value.order_by.return_value.first.return_value = prev
        else:
            m.filter.return_value.first.return_value = None
        return m

    db.query.side_effect = q
    import logging
    caplog.set_level(logging.WARNING)
    warn_if_daily_estimate_jump(
        db, "user", SimpleNamespace(id="osaka"), date(2026, 12, 1), 4 * 3600 + 14 * 60 + 53
    )
    assert any("no new race, recalibration or settings change" in r.message for r in caplog.records)


def test_daily_jump_silent_when_under_threshold(caplog):
    db = MagicMock()
    prev = SimpleNamespace(predicted_seconds=4 * 3600 + 14 * 60, prediction_date=date(2026, 11, 30))
    m = MagicMock()
    m.filter.return_value.order_by.return_value.first.return_value = prev
    db.query.return_value = m
    import logging
    caplog.set_level(logging.WARNING)
    warn_if_daily_estimate_jump(db, "user", SimpleNamespace(id="osaka"), date(2026, 12, 1), 4 * 3600 + 16 * 60)
    assert not any("race estimate moved" in r.message for r in caplog.records)
    assert DAILY_JUMP_WARN_SEC == 5 * 60


def test_daily_jump_silent_when_race_finished_today(caplog):
    db = MagicMock()
    prev = SimpleNamespace(predicted_seconds=4 * 3600 + 27 * 60, prediction_date=date(2026, 11, 29))
    calls = {"n": 0}

    def q(_model):
        calls["n"] += 1
        m = MagicMock()
        if calls["n"] == 1:
            m.filter.return_value.order_by.return_value.first.return_value = prev
        else:
            m.filter.return_value.first.return_value = SimpleNamespace(id="done")
        return m

    db.query.side_effect = q
    import logging
    caplog.set_level(logging.WARNING)
    warn_if_daily_estimate_jump(
        db, "user", SimpleNamespace(id="osaka"), date(2026, 12, 1), 4 * 3600 + 14 * 60
    )
    assert not any("no new race" in r.message for r in caplog.records)
