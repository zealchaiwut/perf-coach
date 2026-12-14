"""#2185 — race-day run linker, saved link, review rule. In-process, no DB, no HTTP."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS
from uuid import uuid4

from backend.services.race_roles import (
    find_race_workout, link_race_workout, review_state,
)
from backend.services.week_view import _day_items, race_cards_for

D = date(2026, 12, 13)


def _race(**kw):
    base = dict(id=uuid4(), name="Adda Half Marathon", race_date=D, distance_km=21.1, status="planned",
                actual_time_seconds=None, workout_id=None, planned_rpe=7, priority="A")
    base.update(kw)
    return NS(**base)


def _run(dist=21.7, d=D, wtype="run", start=None, **kw):
    base = dict(id=uuid4(), name="Night Run", workout_date=d, workout_type=wtype, distance_km=dist,
                duration_seconds=8760, start_time=start, run_subtype=None, session_effort=None,
                reviewed_at=None, tss=148, elapsed_time_seconds=None)
    base.update(kw)
    return NS(**base)


def test_same_date_run_within_15_percent_links():
    w = _run(21.7)
    assert find_race_workout(_race(), [w]) is w


def test_other_date_does_not_link():
    assert find_race_workout(_race(), [_run(d=date(2026, 12, 12))]) is None


def test_bangkok_date_wins_over_workout_date():
    # 23:00 UTC on 12 Dec is 06:00 on 13 Dec in Bangkok
    start = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)
    w = _run(d=date(2026, 12, 12), start=start)
    assert find_race_workout(_race(), [w]) is w


def test_non_run_kind_does_not_link():
    assert find_race_workout(_race(), [_run(wtype="strength")]) is None


def test_distance_outside_15_percent_does_not_link():
    assert find_race_workout(_race(), [_run(10.0), _run(25.0)]) is None


def test_several_candidates_longest_wins():
    short, long_ = _run(19.5), _run(22.0)
    assert find_race_workout(_race(), [short, long_]) is long_


def test_link_sets_saved_link_and_result_time():
    r, w = _race(), _run(elapsed_time_seconds=8760)
    link_race_workout(None, r, w)
    assert r.workout_id == w.id
    assert r.actual_time_seconds == 8760  # 2:26:00


def test_link_keeps_existing_result():
    r = _race(actual_time_seconds=7000)
    link_race_workout(None, r, _run())
    assert r.actual_time_seconds == 7000


def test_unlink_clears_link():
    r, w = _race(), _run()
    link_race_workout(None, r, w)
    link_race_workout(None, r, None)
    assert r.workout_id is None


def test_review_rule():
    race = _race()
    # race-fixed type, RPE only from plan -> suggested, not reviewed
    s = review_state(_run(), race)
    assert s == {"reviewed": False, "rpe": 7, "rpe_suggested": True}
    # race-fixed type + user RPE -> reviewed
    assert review_state(_run(session_effort=7), race)["reviewed"] is True
    # no race, only RPE, type unset -> not reviewed
    assert review_state(_run(session_effort=7), None)["reviewed"] is False
    # user type + RPE -> reviewed
    assert review_state(_run(session_effort=6, run_subtype="easy"), None)["reviewed"] is True
    # explicit confirm
    assert review_state(_run(reviewed_at=datetime.now(timezone.utc)), race)["reviewed"] is True


def test_linked_week_card_is_the_done_card():
    race = _race(actual_time_seconds=8760)
    w = _run()
    link_race_workout(None, race, w)
    cards = race_cards_for(None, None, [race], D, D)
    rc = cards[D.isoformat()]
    assert rc["workout_id"] == str(w.id)
    items = _day_items(D, [], [w], {}, [], rc, lambda r: None, D)
    assert len(items) == 1  # done card replaces the planned race card
    it = items[0]
    assert it["name"] == "Adda Half Marathon" and it["subtitle"] == "Night Run"
    assert it["kind"] == "race" and it["type_label"] == "Race"
    assert it["tss"] == 148 and it["result_seconds"] == 8760
    assert it["review"]["rpe_suggested"] is True


def test_unlinked_race_keeps_planned_card():
    race = _race()
    rc = race_cards_for(None, None, [race], D, D)[D.isoformat()]
    items = _day_items(D, [], [], {}, [], rc, lambda r: None, D)
    assert items[0]["state"] == "race" and items[0]["workout_id"] is None
