"""P5-2 Home lower columns: week, next race, focus teaser, recent, coach."""
from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.services import revamp_home as rh

TODAY = date(2026, 11, 12)
UID = uuid.uuid4()






def test_focus_teaser_uses_rank_axes_not_local_math():
    session = MagicMock()
    fake_axes = [{"axis": "economy", "score": 44, "stale": False}]
    with patch("backend.services.radar_payload.build_radar", return_value={"axes": fake_axes}) as br, \
            patch("backend.services.focus_ranking.rank_axes", return_value={"focus": {"axis": "economy", "score": 44}, "advice": {"economy": "Drills."}}) as rk, \
            patch.object(rh, "next_a_race", return_value=SimpleNamespace(distance_km=42.195)):
        out = rh.build_focus_teaser(session, UID, TODAY)
    assert br.called and rk.called
    assert out["axis"] == "economy"
    assert out["score"] == 44




def test_home_payload_wires_p52_sections():
    session = MagicMock()
    session.get.return_value = SimpleNamespace(name="Zeal")
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
    session.query.return_value.filter.return_value.filter.return_value.all.return_value = []
    with patch.object(rh, "week_board", return_value={"days": []}), \
            patch.object(rh, "build_today_hero", return_value={"state": "empty"}), \
            patch.object(rh, "next_a_race", return_value=None), \
            patch.object(rh, "build_providers", return_value={"strava": {"connected": False}}), \
            patch.object(rh, "newest_due", return_value=None), \
            patch.object(rh, "checkin_state", return_value={"state": "done"}), \
            patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "build_this_week", return_value={"days": []}) as wk, \
            patch.object(rh, "build_next_race_card", return_value={"available": False}) as nr, \
            patch.object(rh, "build_focus_teaser", return_value={}) as fc, \
            patch.object(rh, "build_recent_sessions", return_value=[]) as rs, \
            patch.object(rh, "build_coach_card", return_value={}) as cc:
        out = rh.home_payload(session, UID, today=TODAY)
    assert wk.called and nr.called and fc.called and rs.called and cc.called
    assert "this_week" in out and "recent_sessions" in out