"""#2217: Home race card week target equals the Week header target for the race's week."""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

from backend.services import revamp_home as rh


def test_checklist_line_says_race_not_included():
    out = rh._v4_race_checklist("Bangsaen21", [], 114, date(2026, 12, 16))
    assert out[0]["text"] == "Bangsaen21 week target 114 TSS (race not included)"


def test_card_target_is_week_header_target_for_race_week():
    """In-process fixture (no DB): race two weeks out; card target/week/sessions come from the race week."""
    import uuid
    from datetime import timedelta
    from types import SimpleNamespace

    today = date(2026, 12, 16)
    race_date = date(2027, 1, 3)  # Sunday of the week two weeks after today's week
    race_ws = rh.normalize_week_start(race_date)
    race = SimpleNamespace(id=uuid.uuid4(), name="Bangsaen21", race_date=race_date, notes=None, workout_id=None)
    session = SimpleNamespace(get=lambda *_a, **_k: race)
    row = {"id": str(race.id), "name": race.name, "race_date": race_date.isoformat(), "distance_km": 21.1,
           "distance_label": "21.1 km", "days_to_race": 11, "estimate": {}, "goal_sec": 6000,
           "goal_gap_sec": None, "priority": "A", "role_label": "A race"}
    panel = {"goal_splits": [], "goal_pace_label": "-"}
    header = {"target_tss": 114}
    boards = []

    def fake_board(uid, ws, **_k):
        boards.append(ws)
        return {"days": [{"date": race_date.isoformat(), "items": [{"id": "x", "kind": "run", "name": "Shakeout", "tss": 10}]}]}

    class _Q:
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def all(self): return []

    session.query = lambda *_a, **_k: _Q()
    with patch.object(rh, "build_races_list", return_value=[{"id": str(race.id), "priority": "A", "name": race.name,
                                                             "date_label": "x", "days_to_race": 11}]), \
         patch("backend.services.race_list.upcoming_row", return_value=row), \
         patch.object(rh, "race_plan_panel", return_value=panel), \
         patch.object(rh, "week_board", side_effect=fake_board), \
         patch.object(rh, "revamp_week_load", return_value=header) as load, \
         patch("backend.services.revamp_load_plan.week_target_and_phase", return_value={"phase": "race_week"}):
        card = rh._v4_next_race(session, uuid.uuid4(), today, {"days": []})

    assert load.call_args.args[1] == race_ws
    assert card["race_week"]["target_tss"] == header["target_tss"] == 114
    assert card["race_week"]["week_start"] == race_ws.isoformat()
    assert card["race_week"]["phase"] == "race_week"
    assert boards == [race_ws]
    assert [x["name"] for x in card["race_week"]["sessions"]] == ["Shakeout"]
    assert card["checklist"][0]["text"] == "Bangsaen21 week target 114 TSS (race not included)"
