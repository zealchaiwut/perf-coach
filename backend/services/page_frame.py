"""#2381: the one subtitle for every main page — today's date and the current phase.

One backend owner: Home, Training, Performance, Settings and the check-in all
read this string. Race countdowns live in the race cards, not here.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def fmt_date(d: date) -> str:
    """Thu 24 Dec."""
    return f"{_DAYS[d.weekday()]} {d.day} {_MONTHS[d.month - 1]}"


def phase_words(raw: Optional[str]) -> Optional[str]:
    """peak_hold -> Peak hold (sentence case, never the enum value)."""
    s = (raw or "").replace("_", " ").strip()
    return (s[:1].upper() + s[1:].lower()) if s else None


def subtitle(today: date, phase: Optional[str] = None) -> str:
    p = phase_words(phase)
    return f"{fmt_date(today)} · {p}" if p else fmt_date(today)


def build(session, user_id, today: date) -> dict:
    phase = None
    try:
        from backend.services.revamp_load_plan import revamp_week_load
        from backend.services.weekly_rollup import normalize_week_start

        wl = revamp_week_load(user_id, normalize_week_start(today), session=session, today=today)
        phase = (wl or {}).get("phase")
    except Exception:  # noqa: BLE001 — a missing phase never blocks the page
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            pass
    return {"date": fmt_date(today), "phase": phase_words(phase), "subtitle": subtitle(today, phase)}
