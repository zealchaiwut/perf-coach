"""#2300 checkpoint tracking: race marathon equivalents, windowed checkpoints with met dates (pure, no HTTP)."""
from datetime import date

from backend.models import Race, _race_stamp_equivalent
from backend.services import goal_ladder as gl
from backend.services.riegel import riegel_half_equivalent, riegel_project


def test_finished_race_stores_marathon_equivalent_via_owner():
    r = Race(actual_time_seconds=2 * 3600 + 6 * 60, distance_km=21.0975)
    _race_stamp_equivalent(None, None, r)
    assert r.marathon_equiv_seconds == riegel_project(7560, 21.0975, 42.195)
    open_race = Race(actual_time_seconds=None, distance_km=10)
    _race_stamp_equivalent(None, None, open_race)
    assert open_race.marathon_equiv_seconds is None


def _series(**kw):
    base = {"ctl": [], "runs": [], "weights": [], "splits": []}
    base.update(kw)
    return base


def _cp():
    return gl.step_checkpoints(4 * 3600, est_sec=15000, ref_ctl=50.0, index=0, count=1, weight_goal_kg=70.0)


def test_half_history_shows_progression_and_when_met():
    cp = _cp()
    hist = [{"date": d, "half_equiv_sec": h, "name": n} for d, h, n in
            [("2026-03-01", 7560, "A"), ("2026-06-01", 7320, "B"), ("2026-10-01", cp["half_equiv_sec"] - 5, "C")]]
    assert [x["value"] for x in gl.checkpoint_history(hist, _series())["half"]] == [7560, 7320, cp["half_equiv_sec"] - 5]
    rows = {r["key"]: r for r in gl.windowed_status(cp, _series(), hist, date(2026, 1, 1), date(2026, 12, 31), None, 340.0, date(2026, 12, 22))}
    assert rows["half"]["met"] and rows["half"]["met_on"] == "2026-10-01"


def test_synthetic_checkpoint_met_updates_status_and_count():
    cp = _cp()
    win = (date(2026, 9, 1), date(2026, 12, 31))
    before = gl.windowed_status(cp, _series(), [], *win, None, 340.0, date(2026, 12, 22))
    s = _series(runs=[(date(2026, 10, 5), 32.0)], ctl=[(date(2026, 11, 2), float(cp["ctl_min"]) + 1)])
    after = gl.windowed_status(cp, s, [], *win, None, 340.0, date(2026, 12, 22))
    n = lambda rows: sum(r["met"] for r in rows)
    assert n(after) == n(before) + 2
    got = {r["key"]: r["met_on"] for r in after}
    assert got["longest"] == "2026-10-05" and got["ctl"] == "2026-11-02"
    # the Home card reads the same count
    payload = {"goal": {"type": "marathon"}, "current_index": 0,
               "steps": [{"target_sec": 4 * 3600, "race_name": "Sydney", "met": n(after), "of": len(after)}]}
    assert gl.home_line(payload)["met"] == n(after)


def test_data_outside_window_does_not_count():
    cp = _cp()
    s = _series(runs=[(date(2026, 5, 1), 35.0)], weights=[(date(2026, 5, 1), 65.0)],
                splits=[(date(2026, 5, 1), 30.0, 340.0)])
    rows = {r["key"]: r for r in gl.windowed_status(cp, s, [], date(2026, 9, 1), date(2026, 12, 31), None, 340.0, date(2026, 12, 22))}
    assert not any(rows[k]["met"] for k in ("longest", "weight", "mp"))
    assert rows["longest"]["met_on"] is None


def test_marathon_pace_work_and_weight_met_dates():
    cp = _cp()
    s = _series(splits=[(date(2026, 10, 1), 12.0, 340.0), (date(2026, 10, 8), 12.0, 341.0)],
                weights=[(date(2026, 11, 1), 69.5)])
    rows = {r["key"]: r for r in gl.windowed_status(cp, s, [], date(2026, 9, 1), date(2026, 12, 31), None, 340.0, date(2026, 12, 22))}
    assert rows["mp"]["met"] and rows["mp"]["met_on"] == "2026-10-08"
    assert rows["weight"]["met_on"] == "2026-11-01"


def test_step_window_runs_from_previous_step_date():
    steps = [{"target_sec": 1, "date": "2027-02-28"}, {"target_sec": 2, "date": "2027-08-29"}]
    assert gl.step_window(steps, 1, date(2026, 12, 22)) == (date(2027, 3, 1), date(2027, 8, 29))
