"""#2051 — week = Mon..Sun Bangkok; same days/totals for every screen."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS

from backend.services.week_view import build_week_view, week_bounds

SUN = date(2026, 12, 6)


def P(i, d, status="planned", src="coach", wid=None, name="x"):
    return NS(id=i, planned_date=d, status=status, plan_source=src, matched_workout_id=wid,
              name=name, session_type="run", created_at=None, match_swapped=False)


def W(i, d, tss, km=0, start=None):
    return NS(id=i, workout_date=d, start_time=start, tss=tss, distance_km=km, name=f"w{i}", workout_type="run")


def test_sunday_belongs_to_week_starting_previous_monday():
    assert week_bounds(SUN) == (date(2026, 11, 30), SUN)
    assert week_bounds(date(2026, 12, 7)) == (date(2026, 12, 7), date(2026, 12, 13))


def test_late_sunday_utc_workout_is_monday_in_bangkok():
    # 20:00 UTC Sun 6 Dec == 03:00 Mon 7 Dec Bangkok
    st = datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)
    w = W("a", date(2026, 12, 6), 50, start=st)
    v = build_week_view([], [w], SUN, SUN)
    assert v["totals"]["done_tss"] == 0
    v2 = build_week_view([], [w], date(2026, 12, 7), SUN)
    assert v2["totals"]["done_tss"] == 50


def test_totals_and_states_on_sunday():
    planned = [
        P("m", date(2026, 11, 30), "missed"),
        P("t", date(2026, 12, 1), "done_auto", wid="w1"),
        P("l", SUN, "done_auto", wid="w2"),
        P("d", date(2026, 12, 2), "draft", src="draft"),
    ]
    ws = [W("w1", date(2026, 12, 1), 150.4, 10), W("w2", SUN, 195, 12)]
    v = build_week_view(planned, ws, SUN, SUN, target_tss=315)
    assert [d["state"] for d in v["days"]] == ["missed", "done", "rest", "rest", "rest", "rest", "done"]
    assert v["totals"]["done_tss"] == 345 and v["totals"]["target_tss"] == 315
    assert v["totals"]["km"] == 22.0
    assert all(p["source"] != "draft" for d in v["days"] for p in d["planned"])


def test_rest_day_is_not_missed():
    v = build_week_view([], [], SUN, SUN)
    assert {d["state"] for d in v["days"][:6]} == {"rest"}


def test_tss_never_negative():
    v = build_week_view([], [W("a", SUN, -5)], SUN, SUN)
    assert v["totals"]["done_tss"] == 0
