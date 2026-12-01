"""Gap-to-goal chart: date x-scale, round ticks, forecast label collision."""
from datetime import date

import pytest

from backend.services.gap_chart import (
    MINUS,
    chart_window_start,
    format_gap_minutes,
    format_gap_tick,
    gap_minutes,
    gap_ticks,
    month_firsts,
    place_forecast_labels,
    x_for_date,
)


def test_x_for_date_is_linear_in_calendar_not_index():
    start, end = date(2026, 9, 1), date(2027, 2, 28)
    x0, x1 = 0.0, 1000.0
    mid = x_for_date(date(2026, 12, 1), start, end, x0, x1)
    span = (end - start).days
    expected = 1000.0 * (date(2026, 12, 1) - start).days / span
    assert mid == pytest.approx(expected)
    assert 490 < mid < 520
    assert x_for_date(date(2026, 9, 2), start, end, x0, x1) < x_for_date(
        date(2027, 2, 1), start, end, x0, x1
    )


def test_x_for_date_today_about_halfway_on_osaka_axis():
    x = x_for_date(date(2026, 12, 1), date(2026, 9, 1), date(2027, 2, 28), 0, 100)
    assert 48 < x < 53


def test_chart_window_is_later_of_season_start_and_twelve_weeks():
    today = date(2026, 12, 1)
    twelve = date(2026, 9, 8)
    assert chart_window_start(date(2026, 5, 19), today) == twelve
    assert chart_window_start(date(2026, 11, 30), today) == date(2026, 11, 30)


def test_gap_ticks_are_round_minutes_and_include_zero():
    ticks = gap_ticks(-15.1, 2.9)
    assert 0 in ticks
    assert 4 <= len(ticks) <= 6
    assert all(t % 5 == 0 for t in ticks)
    labels = [format_gap_tick(t) for t in ticks]
    assert "0" in labels
    assert any(lab.startswith("+") or lab.startswith(MINUS) for lab in labels if lab != "0")


def test_gap_ticks_prefers_five_ten_or_fifteen():
    for lo, hi in ((-27, 3), (-8, 8), (-40, 5)):
        ticks = gap_ticks(lo, hi)
        step = ticks[1] - ticks[0]
        assert step in (5, 10, 15, 20, 30, 60)
        assert 4 <= len(ticks) <= 6 or step >= 20


def test_gap_minutes_and_format():
    assert gap_minutes(4 * 3600 + 14 * 60 + 53, 4 * 3600 + 30 * 60) == pytest.approx(-15.116, abs=0.01)
    assert format_gap_minutes(-15 - 7 / 60) == MINUS + "15:07"
    assert format_gap_minutes(2 + 54 / 60) == "+2:54"


def test_place_forecast_labels_keeps_six_px_gap():
    placed = place_forecast_labels([100, 102, 104], min_gap=6)
    assert placed[1] - placed[0] >= 6
    assert placed[2] - placed[1] >= 6
    tight = place_forecast_labels([50, 50, 50], min_gap=6, y_min=40, y_max=80)
    ys = sorted(tight)
    assert ys[1] - ys[0] >= 6
    assert ys[2] - ys[1] >= 6
    assert ys[0] >= 40


def test_month_firsts_lists_calendar_months():
    months = month_firsts(date(2026, 9, 8), date(2027, 2, 28))
    assert months[0] == date(2026, 10, 1)
    assert months[-1] == date(2027, 2, 1)
