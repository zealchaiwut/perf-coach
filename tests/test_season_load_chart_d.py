"""Season load chart 18d: current_week, done_race_tss, and shared this-week numbers."""
import inspect
from datetime import date, timedelta
from types import SimpleNamespace

from backend.services import season_overview as so
from backend.services.home_cache import SNAPSHOT_KEY_SEASON, snapshot_drop
from backend.services.week_view import build_week_view

TODAY = date(2026, 12, 18)  # Friday
WEEK = date(2026, 12, 14)


def _item(day, *, kind="run", status="planned", tss=0):
    return {
        "date": day.isoformat(),
        "kind": kind,
        "status": status,
        "tss": tss,
        "estimated_tss": tss,
        "logged_tss": tss if status == "done" else None,
    }


def _day(day, items):
    return {"date": day.isoformat(), "items": items}


def _view(today, days, **totals):
    ws = today - timedelta(days=today.weekday())
    base = {
        "done_tss": 0,
        "planned_tss": 0,
        "missed_tss": 0,
        "planned_to_date_tss": 0,
        "target_tss": 180,
    }
    base.update(totals)
    return {
        "week_start": ws.isoformat(),
        "week_end": (ws + timedelta(days=6)).isoformat(),
        "phase": "build",
        "tss_total": base["done_tss"],
        "race_planned_tss": totals.get("race_planned_tss", 0),
        "totals": base,
        "days": days,
    }


def test_current_week_normal():
    mon = WEEK
    days = [
        _day(mon, [_item(mon, status="done", tss=40)]),
        _day(mon + timedelta(days=1), [_item(mon + timedelta(days=1), status="done", tss=30)]),
        _day(mon + timedelta(days=5), [_item(mon + timedelta(days=5), status="planned", tss=50)]),
    ]
    cw = so.current_week_from_view(
        _view(TODAY, days, done_tss=70, planned_tss=50, planned_to_date_tss=70, target_tss=180),
        TODAY,
    )
    assert cw["done_tss"] == 70
    assert cw["target_tss"] == 180
    assert cw["planned_remaining_tss"] == 50
    assert cw["missed_tss"] == 0
    assert cw["race_tss"] == 0
    assert cw["pace"] == "on pace"
    assert cw["pace_pct"] == 39
    assert cw["today_index"] == 4
    assert [d["state"] for d in cw["days"]] == [
        "done", "done", "empty", "empty", "empty", "planned", "empty"
    ]
    assert cw["days"][4]["letter"] == "F"
    assert cw["phase"] == "Build"
    assert cw["span"] == "14 – 20 DEC"


def test_current_week_race_week_14_20_dec():
    wed = date(2026, 12, 16)
    sat = date(2026, 12, 19)
    sun = date(2026, 12, 20)
    days = [
        _day(wed, [_item(wed, status="done", tss=81)]),
        _day(sat, [_item(sat, status="planned", tss=29)]),
        _day(sun, [_item(sun, kind="race", status="planned", tss=161)]),
    ]
    view = _view(
        TODAY, days,
        done_tss=81, planned_tss=29, missed_tss=0, planned_to_date_tss=81,
        target_tss=109, race_planned_tss=161,
    )
    view["phase"] = "mini_taper"
    cw = so.current_week_from_view(view, TODAY)
    assert cw["done_tss"] == 81
    assert cw["planned_remaining_tss"] == 29
    assert cw["missed_tss"] == 0
    assert cw["race_tss"] == 161
    assert cw["target_tss"] == 109
    assert cw["pace_pct"] == 74
    assert cw["pace"] == "on pace"
    assert cw["phase"] == "Mini-taper"
    assert cw["span"] == "14 – 20 DEC"
    assert cw["days"][2]["letter"] == "W"
    assert cw["days"][2]["state"] == "done" and cw["days"][2]["done_tss"] == 81
    assert cw["days"][5]["letter"] == "S"
    assert cw["days"][5]["state"] == "planned" and cw["days"][5]["planned_tss"] == 29
    assert cw["days"][6]["letter"] == "S"
    assert cw["days"][6]["state"] == "race" and cw["days"][6]["race_tss"] == 161
    assert cw["days"][4]["state"] == "empty"


def test_current_week_missed_session_is_behind():
    tue = date(2026, 12, 15)
    days = [_day(tue, [_item(tue, status="missed", tss=40)])]
    cw = so.current_week_from_view(
        _view(TODAY, days, done_tss=20, planned_tss=0, missed_tss=40, planned_to_date_tss=60, target_tss=180),
        TODAY,
    )
    assert cw["days"][1]["state"] == "missed"
    assert cw["days"][1]["planned_tss"] == 40
    assert cw["missed_tss"] == 40
    assert cw["pace"] == "behind"


def test_current_week_today_monday_and_sunday():
    monday = date(2026, 12, 14)
    cw = so.current_week_from_view(_view(monday, [], done_tss=0, target_tss=100), monday)
    assert cw["today_index"] == 0
    assert cw["days"][0]["letter"] == "M"
    assert cw["pace"] == "on pace"

    sunday = date(2026, 12, 20)
    cw = so.current_week_from_view(
        _view(sunday, [], done_tss=90, planned_to_date_tss=70, target_tss=100),
        sunday,
    )
    assert cw["today_index"] == 6
    assert cw["days"][6]["letter"] == "S"
    assert cw["pace"] == "ahead"
    assert cw["week_start"] == "2026-12-14"


class _RaceQ:
    def __init__(self, rows):
        self.rows = rows
        self.joined = False

    def join(self, *a, **k):
        self.joined = True
        return self

    def filter(self, *a):
        return self

    def all(self):
        return self.rows if self.joined else []


class _Db:
    def __init__(self, rows):
        self.q = _RaceQ(rows)

    def query(self, *a):
        return self.q


def test_done_race_tss_uses_the_race_link():
    src = inspect.getsource(so._done_race_tss_by_week)
    assert "Race.workout_id" in src
    weeks = [{"week_start": date(2026, 11, 30)}, {"week_start": date(2026, 12, 7)}]
    linked = _Db([(date(2026, 12, 6), 172.0)])
    out = so._done_race_tss_by_week(linked, None, weeks, TODAY)
    assert linked.q.joined
    assert out == {"2026-11-30": 172, "2026-12-07": 0}
    empty = so._done_race_tss_by_week(_Db([]), None, weeks, TODAY)
    assert empty == {"2026-11-30": 0, "2026-12-07": 0}


def test_same_numbers_as_week_header_and_home():
    """Season, the Week header and Home read one week_view.

    Week header logged_tss is week_view tss_total, which _with_view sets to
    totals.done_tss. Home kpis.week.totals.done_tss is that same field, and
    its target_tss is the week target stored on the view.
    """
    view = _view(
        TODAY, [],
        done_tss=81, planned_tss=29, target_tss=109, planned_to_date_tss=81,
        race_planned_tss=161,
    )
    cw = so.current_week_from_view(view, TODAY)
    header_logged = int(view["tss_total"])
    header_target = int(round(view["totals"]["target_tss"]))
    home_done = int(view["totals"]["done_tss"] or 0)
    home_target = header_target
    assert cw["done_tss"] == header_logged == home_done == 81
    assert cw["target_tss"] == header_target == home_target == 109


def test_week_view_totals_count_missed_and_planned_to_date():
    mon = date(2026, 12, 14)
    wed = date(2026, 12, 16)
    sat = date(2026, 12, 19)

    def row(d, name):
        return SimpleNamespace(
            id=name, planned_date=d, status="planned", session_type="run",
            plan_source="user", matched_workout_id=None, name=name,
            structure={}, skip_reason=None, match_swapped=False, created_at=None,
        )

    view = build_week_view(
        [row(mon, "mon"), row(wed, "wed"), row(sat, "sat")],
        [],
        mon,
        TODAY,
        target_tss=109,
        estimate_tss=lambda r: 40,
    )
    assert view["totals"]["missed_tss"] == 80  # Monday and Wednesday are already past
    assert view["totals"]["planned_to_date_tss"] == 80
    assert view["totals"]["planned_tss"] == 40  # Saturday still ahead
    assert view["totals"]["target_tss"] == 109


def test_season_snapshot_drops_with_home():
    src = inspect.getsource(snapshot_drop)
    assert "SNAPSHOT_KEY_SEASON" in src
    assert SNAPSHOT_KEY_SEASON == "derived:season:overview"
