"""#2277 rework: one-week drafting (preview) is under 400 ms and does not query per slot / day."""
import time
import uuid
from datetime import date

import pytest
from sqlalchemy import event

from backend.db import engine
from backend.models import User
from backend.services import week_draft

WS = date(2027, 1, 18)


@pytest.fixture()
def uid(db_session=None):
    from sqlalchemy.orm import Session
    with Session(engine) as s:
        u = User(name=f"t2277-{uuid.uuid4().hex[:8]}")
        s.add(u)
        s.commit()
        yield u.id
        s.query(User).filter(User.id == u.id).delete()
        s.commit()


def test_preview_week_under_400ms_and_bounded_queries(uid):
    from sqlalchemy.orm import Session
    with Session(engine) as db:
        week_draft.preview_week(db, uid, WS)  # warm caches
        n = []
        listener = lambda *a, **k: n.append(1)
        event.listen(engine, "before_cursor_execute", listener)
        try:
            t = time.perf_counter()
            res = week_draft.preview_week(db, uid, WS)
            dt = time.perf_counter() - t
        finally:
            event.remove(engine, "before_cursor_execute", listener)
    assert res["sessions"], "a week is drafted"
    assert dt < 0.4, f"{dt * 1000:.0f} ms"
    assert len(n) <= 20, f"{len(n)} queries: something queries per slot or per day"


def test_draft_week_with_layer2_compute_under_400ms():
    """DB-free: the drafting engine plus the session builder is far inside the budget (runs everywhere)."""
    from backend.services import athlete_profile as ap
    from backend.services.week_draft import draft_week

    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    ctx = {"profile": {"thresholds": th, "zones": ap.build_zones(297, 360),
                       "history": {"longest_run_4w": {"minutes": 146}}, "strength": {},
                       "inputs": {"checkin": None, "pain_flags": []}},
           "ladder_state": {"intervals": "I3", "threshold": "T3"}, "history": [], "tsb": None,
           "today": date(2026, 12, 21)}

    def run():
        return draft_week(WS, phase="build", training_tss=329, target_tss=329, stage="mid", threshold_pace=360,
                          rest_days=[0, 4], layer2=ctx, weeks_to_a=6)

    run()
    t = time.perf_counter()
    for _ in range(10):
        run()
    per = (time.perf_counter() - t) / 10
    assert per < 0.4, f"{per * 1000:.0f} ms"
