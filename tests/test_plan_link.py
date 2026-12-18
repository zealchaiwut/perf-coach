"""Same-week plan link for the review card (design 19f). In-process, no database."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from backend.services.plan_link import (
    PlanLinkConflict,
    apply_review_link,
    plan_link_options,
    plan_links_for,
    set_link,
)
from backend.services.plan_matching import reconcile_user
from backend.services.season_overview import current_week_from_view
from backend.services.week_view import build_week_view

TODAY = date(2026, 12, 18)
WS = date(2026, 12, 14)
UID = uuid4()


def plan(d, name="Easy 4 km", *, status="planned", wid=None, st="run", subtype="easy", excluded=None, user=UID):
    return NS(
        id=uuid4(), user_id=user, planned_date=d, name=name, status=status, plan_source="coach",
        session_type=st, matched_workout_id=wid, structure={"run_subtype": subtype, "duration_minutes": 30},
        excluded_workout_ids=excluded, created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        short_reason=None, count_as_done=False, updated_at=None, match_swapped=False,
    )


def run(d, *, tss=34, km=5.0, subtype="easy", user=UID):
    return NS(
        id=uuid4(), user_id=user, workout_date=d, name="Run 5000", workout_type="run",
        run_subtype=subtype, distance_km=km, duration_seconds=29 * 60, tss=tss,
        session_effort=None, remarks=None, reviewed_at=None, source="strava",
    )


def opts(w, rows, races=None, tss=None):
    tss = tss if tss is not None else {str(r.id): 29 for r in rows}
    return plan_link_options(None, UID, w, today=TODAY, rows=rows, tss_by_id=tss, race_dates=set(races or []))


def test_thu_run_suggests_friday_easy_one_day_early():
    fri = plan(date(2026, 12, 18), "Easy 4 km")
    w = run(date(2026, 12, 17))
    out = opts(w, [fri])
    assert out["suggested_planned_id"] == str(fri.id)
    hit = out["options"][0]
    assert hit["days_offset"] == -1
    assert "done 1 day early" in hit["reason"]
    assert hit["day_label"] == "FRI 18"


def test_session_matched_elsewhere_is_done_and_not_selectable():
    other = plan(date(2026, 12, 15), status="done_manual", wid=uuid4())
    w = run(date(2026, 12, 17))
    hit = opts(w, [other])["options"][0]
    assert hit["state"] == "done" and hit["selectable"] is False
    assert "already done" in hit["reason"]


def test_race_is_listed_but_not_suggested():
    race = plan(date(2026, 12, 20), "Race · Half marathon", st="race", subtype="race")
    easy = plan(date(2026, 12, 18), "Easy 4 km")
    w = run(date(2026, 12, 17), km=5)
    out = opts(w, [race, easy])
    race_opt = next(o for o in out["options"] if o["planned_id"] == str(race.id))
    assert race_opt["selectable"] is False
    assert "race day" in race_opt["reason"] and "5 km" in race_opt["reason"]
    assert out["suggested_planned_id"] == str(easy.id)


def test_next_week_is_not_listed():
    later = plan(date(2026, 12, 21), "Easy 4 km")
    fri = plan(date(2026, 12, 18))
    out = opts(run(date(2026, 12, 17)), [later, fri])
    assert [o["planned_id"] for o in out["options"]] == [str(fri.id)]


def test_excluded_workout_is_not_suggested():
    w = run(date(2026, 12, 17))
    fri = plan(date(2026, 12, 18), excluded=[str(w.id)])
    out = opts(w, [fri])
    assert out["suggested_planned_id"] is None
    assert out["options"][0]["selectable"] is True


class _Q:
    def __init__(self, rows):
        self.rows = list(rows)

    def filter(self, *a, **k):
        return self

    def order_by(self, *a):
        return self

    def all(self):
        return list(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class _S:
    def __init__(self, plans, works=None):
        self.plans = plans
        self.works = works or []
        self.queries = 0
        self.committed = False

    def query(self, *ents):
        self.queries += 1
        name = getattr(ents[0], "__name__", "") if ents else ""
        if name == "PlannedSession":
            return _Q(self.plans)
        if name == "Workout":
            return _Q(self.works)
        return _Q([])

    def get(self, model, pk):
        return next((p for p in self.plans if str(p.id) == str(pk)), None)

    def commit(self):
        self.committed = True

    def flush(self):
        return None


@pytest.fixture
def quiet_side(monkeypatch):
    monkeypatch.setattr("backend.services.plan_link.planned_tss_estimates", lambda *a, **k: {})
    monkeypatch.setattr(
        "backend.services.plan_match_apply.apply_planned_session_to_workout",
        lambda *a, **k: {"tss_applied": False},
    )


def test_set_moves_the_link_and_week_view_says_early(quiet_side):
    w = run(date(2026, 12, 17), tss=34)
    a = plan(date(2026, 12, 16), "Intervals", status="done_manual", wid=w.id, subtype="interval")
    b = plan(date(2026, 12, 18), "Easy 4 km")
    sess = _S([a, b], [w])
    user = NS(id=UID)
    set_link(sess, user, w, b.id, TODAY)
    assert a.matched_workout_id is None and a.status == "planned"
    assert str(w.id) in (a.excluded_workout_ids or [])
    assert b.matched_workout_id == w.id and b.status == "done_manual"
    view = build_week_view([a, b], [w], WS, TODAY, estimate_tss=lambda r: 29)
    thu = next(d for d in view["days"] if d["date"] == "2026-12-17")
    card = next(c for c in thu["cards"] if c["workout_id"] == str(w.id) or c["workout_id"] == w.id)
    assert card["moved_from"]["direction"] == "early"
    assert card["moved_from"]["workout_day_label"] == "Thu"
    fri = next(d for d in view["days"] if d["date"] == "2026-12-18")
    assert fri["ghosts"][0]["label"] == "done Thu \u21b6"


def test_none_unlinks_and_reconcile_does_not_repair(quiet_side):
    w = run(date(2026, 12, 17))
    fri = plan(date(2026, 12, 18), status="done_manual", wid=w.id)
    sess = _S([fri], [w])
    apply_review_link(sess, NS(id=UID), w, {"link": "none"}, TODAY)
    assert fri.matched_workout_id is None
    assert str(w.id) in fri.excluded_workout_ids
    assert w.reviewed_at is not None
    reconcile_user(sess, UID)
    assert fri.matched_workout_id is None


def test_keep_and_empty_body_only_review(quiet_side):
    w = run(date(2026, 12, 17))
    fri = plan(date(2026, 12, 18), status="done_manual", wid=w.id)
    sess = _S([fri], [w])
    apply_review_link(sess, NS(id=UID), w, None, TODAY)
    assert fri.matched_workout_id == w.id and w.reviewed_at is not None
    w2 = run(date(2026, 12, 17))
    fri2 = plan(date(2026, 12, 18), status="done_manual", wid=w2.id)
    apply_review_link(_S([fri2], [w2]), NS(id=UID), w2, {"link": "keep"}, TODAY)
    assert fri2.status == "done_manual" and fri2.matched_workout_id == w2.id


def test_409_for_another_user_or_another_week(quiet_side):
    w = run(date(2026, 12, 17))
    theirs = plan(date(2026, 12, 18), user=uuid4())
    nxt = plan(date(2026, 12, 21))
    user = NS(id=UID)
    with pytest.raises(PlanLinkConflict) as other:
        set_link(_S([theirs]), user, w, theirs.id, TODAY)
    assert other.value.status == 409
    with pytest.raises(PlanLinkConflict) as week:
        set_link(_S([nxt]), user, w, nxt.id, TODAY)
    assert week.value.status == 409 and "another week" in week.value.detail


def test_linking_agrees_across_week_home_and_season():
    fri = plan(date(2026, 12, 18), "Easy 4 km")
    before = build_week_view([fri], [], WS, TODAY, estimate_tss=lambda r: 29, target_tss=111)
    w = run(date(2026, 12, 17), tss=34)
    fri.matched_workout_id = w.id
    fri.status = "done_manual"
    after = build_week_view([fri], [w], WS, TODAY, estimate_tss=lambda r: 29, target_tss=111)
    assert after["totals"]["done_tss"] - before["totals"]["done_tss"] == 34
    assert after["totals"]["planned_tss"] - before["totals"]["planned_tss"] == -29
    assert after["totals"]["missed_tss"] == before["totals"]["missed_tss"]
    season = current_week_from_view(after, TODAY)
    home = {
        "done_tss": after["totals"]["done_tss"],
        "planned_tss": after["totals"]["planned_tss"],
        "missed_tss": after["totals"]["missed_tss"],
    }
    assert season["done_tss"] == home["done_tss"] == 34
    assert season["planned_remaining_tss"] == home["planned_tss"] == 0
    assert season["missed_tss"] == home["missed_tss"] == 0


def test_plan_links_for_two_weeks_is_two_queries(monkeypatch):
    monkeypatch.setattr("backend.services.plan_link.planned_tss_estimates", lambda *a, **k: {})
    works = [run(date(2026, 12, 10 + i)) for i in range(7)]
    sess = _S([], works)
    plan_links_for(sess, UID, works, TODAY)
    assert sess.queries <= 2


def test_plan_options_returns_quickly():
    import time
    rows = [plan(WS + __import__("datetime").timedelta(days=i), f"Day {i}") for i in range(7)]
    w = run(date(2026, 12, 17))
    start = time.perf_counter()
    opts(w, rows)
    assert time.perf_counter() - start < 0.15
