"""#2051 — next session is never a past day; today shows the replacing workout."""
from datetime import date

from backend.services.week_view import build_week_view
from tests.test_2051__week_view_boundaries import P, W

SUN = date(2026, 12, 6)


def test_missed_monday_is_never_next():
    planned = [P("lower", date(2026, 11, 30), "missed", name="Strength A")]
    v = build_week_view(planned, [], SUN, SUN)
    assert v["next"] is None


def test_next_is_first_session_of_next_monday_after_accept():
    cur = [P("lower", date(2026, 11, 30), "missed")]
    nxt = [P("n1", date(2026, 12, 7), name="Strength A"), P("n2", date(2026, 12, 8))]
    v = build_week_view(nxt, [], date(2026, 12, 7), SUN)
    assert v["next"]["id"] == "n1"
    assert build_week_view(cur, [], SUN, SUN)["next"] is None


def test_drafts_are_not_next():
    v = build_week_view([P("d", date(2026, 12, 7), "draft", src="draft")], [], date(2026, 12, 7), SUN)
    assert v["next"] is None


def test_done_and_skipped_are_skipped_over():
    planned = [P("a", date(2026, 12, 7), "skipped"), P("b", date(2026, 12, 8), "planned")]
    v = build_week_view(planned, [], date(2026, 12, 7), SUN)
    assert v["next"]["id"] == "b"


def test_today_shows_replacing_workout_as_done():
    planned = [P("long", SUN, "done_auto", wid="t", name="Long run 20 km")]
    v = build_week_view(planned, [W("t", SUN, 195, 12)], SUN, SUN)
    assert v["today"]["state"] == "done" and v["today"]["match"]["name"] == "wt"
