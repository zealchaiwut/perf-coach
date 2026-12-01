"""Pure helpers for the Season gap-to-goal chart.

Kept in Python so tests can pin the date x-scale, round minute ticks, and
forecast-label collision rule without running a browser.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Iterable, Optional

MINUS = "\u2212"


def x_for_date(day: date, start: date, end: date, x0: float, x1: float) -> float:
    """Map a calendar date to a pixel. Never uses an array index."""
    span = (end - start).days
    if span <= 0:
        return float(x0)
    return float(x0) + ((day - start).days / span) * (float(x1) - float(x0))


def chart_window_start(season_start: Optional[date], today: date, weeks_back: int = 12) -> date:
    """Later of season start and N weeks ago."""
    floor = today - timedelta(weeks=weeks_back)
    if season_start is None:
        return floor
    return max(season_start, floor)


def gap_minutes(estimate_sec: Optional[float], goal_sec: Optional[float]) -> Optional[float]:
    if estimate_sec is None or goal_sec is None:
        return None
    return (float(estimate_sec) - float(goal_sec)) / 60.0


def gap_ticks(min_m: float, max_m: float) -> list[int]:
    """4–6 round ticks at 5, 10 or 15 min, always including 0."""
    lo = min(float(min_m), float(max_m), 0.0)
    hi = max(float(min_m), float(max_m), 0.0)
    if hi - lo < 1:
        lo, hi = lo - 10, hi + 10
    chosen: list[int] = []
    for step in (5, 10, 15, 20, 30, 60):
        nice_lo = int(math.floor(lo / step) * step)
        nice_hi = int(math.ceil(hi / step) * step)
        ticks = list(range(nice_lo, nice_hi + 1, step))
        if 4 <= len(ticks) <= 6:
            return ticks
        if not chosen or abs(len(ticks) - 5) < abs(len(chosen) - 5):
            chosen = ticks
    return chosen or [0]


def format_gap_minutes(minutes: float) -> str:
    sign = MINUS if minutes < 0 else "+"
    sec = int(round(abs(minutes) * 60))
    m, s = divmod(sec, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{sign}{h}:{m:02d}:{s:02d}"
    return f"{sign}{m}:{s:02d}"


def format_gap_tick(minutes: int) -> str:
    if minutes == 0:
        return "0"
    return f"+{minutes}" if minutes > 0 else f"{MINUS}{abs(minutes)}"


def place_forecast_labels(
    ys: Iterable[float],
    min_gap: float = 6.0,
    y_min: Optional[float] = None,
    y_max: Optional[float] = None,
) -> list[float]:
    """Push SVG y positions apart so neighbours keep ``min_gap`` pixels."""
    vals = [float(y) for y in ys]
    if not vals:
        return []
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    placed = list(vals)
    last: Optional[float] = None
    for i in order:
        y = placed[i]
        if last is not None and y < last + min_gap:
            y = last + min_gap
        placed[i] = y
        last = y
    if y_max is not None and placed[order[-1]] > y_max:
        shift = placed[order[-1]] - y_max
        for i in order:
            placed[i] -= shift
        last = None
        for i in order:
            y = placed[i]
            if y_min is not None:
                y = max(y, y_min)
            if last is not None and y < last + min_gap:
                y = last + min_gap
            placed[i] = y
            last = y
    if y_min is not None and placed[order[0]] < y_min:
        shift = y_min - placed[order[0]]
        for i in order:
            placed[i] += shift
    return placed


def month_firsts(start: date, end: date) -> list[date]:
    out: list[date] = []
    y, m = start.year, start.month
    cur = date(y, m, 1)
    if cur < start:
        if m == 12:
            cur = date(y + 1, 1, 1)
        else:
            cur = date(y, m + 1, 1)
    while cur <= end:
        out.append(cur)
        if cur.month == 12:
            cur = date(cur.year + 1, 1, 1)
        else:
            cur = date(cur.year, cur.month + 1, 1)
    return out
