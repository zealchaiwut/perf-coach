"""#2064 Home: one request, skeletons, chips, Osaka, formatting."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.services import revamp_home as rh

JS = Path("frontend/js/v3-home.js").read_text(encoding="utf-8")
HTML = Path("frontend/pages/v2-home.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)


def _race(name, d, pri):
    return SimpleNamespace(id=uuid.uuid4(), name=name, race_date=d, priority=pri)


def _session_with(rows):
    s = MagicMock()
    s.query.return_value.filter.return_value.order_by.return_value.all.return_value = rows
    return s


def test_one_request_for_home():
    assert JS.count("fetch(") == 1  # the single Home GET
    assert '"/api/home/revamp"' in JS
    for other in ("/api/season", "/api/load-plan", "/api/training-load", "/api/auth/me", "/api/plan/revamp-week"):
        assert other not in JS


def test_skeleton_cards_and_no_loading_text():
    assert "v3-skel" in JS and "v3-skel" in HTML
    assert "Loading" not in HTML
    assert "Loading" not in JS


def test_display_name_capitalised():
    assert rh.display_name("zeal") == "Zeal"
    assert rh.display_name("  ") is None


def test_osaka_included_when_not_among_first_three():
    races = [
        _race("Adda", date(2026, 12, 13), "C"),
        _race("Bangsaen21", date(2026, 12, 20), "B"),
        _race("Tune", date(2027, 1, 10), "B"),
        _race("Osaka Marathon", date(2027, 2, 28), "A"),
    ]
    out = rh.build_races_list(_session_with(races), uuid.uuid4(), TODAY)
    names = [r["name"] for r in out]
    assert "Osaka Marathon" in names and len(out) == 3
    osaka = next(r for r in out if r["name"] == "Osaka Marathon")
    assert osaka["date_label"] == "28 Feb" and osaka["days_to_race"] == 83


def test_form_line_plain_meaning():
    assert rh.form_meaning(-12) == "Freshness −12: normal in a build week"
    assert rh.form_meaning(None) is None


def test_chips_carry_actions():
    now = datetime(2026, 12, 7, tzinfo=timezone.utc)
    providers = {"strava": {"connected": True, "last_success_at": "2026-12-02T00:00:00+00:00"}}
    alerts = [{"rule_id": "weekly_checkin", "message": "x", "href": "/coach"}]
    chips = rh.build_chips(providers, alerts, now=now)
    assert chips[0]["label"] == "Strava 5 days old" and chips[0]["action"] == "Sync"
    assert any(c["label"] == "Check-in due" and c["action"] == "Open" for c in chips)
    assert len(chips) == 2


def test_week_bar_labelled_and_basics_copy():
    assert "TSS done" in JS
    assert "under 10 s" not in JS
    assert "Morning weight (kg)" in JS and "placeholder" in JS
    assert "rv-mono" not in JS.split("function renderBasics")[1].split("function renderFocus")[0].split("Steps")[1][:200]
    assert "Queue" in JS


def test_start_on_phone_is_secondary():
    assert "v3-start-link" in JS
    assert "rv-btn--secondary" not in JS


def test_date_formats():
    assert rh.fmt_day_short(date(2026, 12, 6)) == "6 Dec"
