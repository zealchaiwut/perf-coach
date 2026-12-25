"""#2108 drawer actions for partial, moved and missed sessions. Board: WeekScenarios.dc.html."""
import json
import pathlib
import shutil
import subprocess
from datetime import date
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import plan_actions as pa
from backend.services.week_view import build_week_view

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
VIEW = "frontend/js/lib/session-drawer-view.js"
CTRL = (ROOT / "frontend/js/v2-session-drawer.js").read_text()


def call(expr):
    script = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}};"
              "require(%r);console.log(JSON.stringify(%s))" % (str(ROOT / VIEW), expr))
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout)


def plan(d, mins, name="Easy 35 min", status="done_auto", wid="w", **kw):
    return NS(id="p", planned_date=d, status=status, plan_source="coach", matched_workout_id=wid, name=name,
              session_type="run", created_at=None, match_swapped=False, structure={"blocks": [{"duration_min": mins}]},
              session_v2=None, skip_reason=None, count_as_done=False, **kw)


def work(d, secs, tss=45):
    return NS(id="w", workout_date=d, start_time=None, tss=tss, distance_km=5.0, name="Run",
              workout_type="run", duration_seconds=secs)


# Moved ----------------------------------------------------------------------
def test_match_reason_moved_one_day_later():
    p = plan(date(2026, 12, 15), 35)
    w = work(date(2026, 12, 16), 38 * 60)
    assert pa.match_reason(p, w, "easy") == "Matched by type (easy) and duration (38 vs 35 min), one day later."


# Partial --------------------------------------------------------------------
def test_partial_total_text_tss_counts_done():
    p = plan(date(2026, 12, 17), 60, "Tempo 3 × 10 min")
    w = work(date(2026, 12, 17), 35 * 60, tss=45)
    t = pa.partial_total(p, w, 78, 45)
    assert t["text"] == "35 min of 1 h 00 · 45 of 78 TSS"


def test_count_as_done_flips_partial_card_but_keeps_tss():
    d = date(2026, 12, 17)
    ws, today = date(2026, 12, 14), date(2026, 12, 20)
    p = plan(d, 60, "Tempo")
    w = work(d, 35 * 60, tss=45)
    card = lambda: next(c for c in build_week_view([p], [w], ws, today)["days"][3]["cards"] if c["kind"] == "done")
    assert card()["state"] == "partial" and card()["percent"] == 58
    p.count_as_done = True
    assert card()["state"] == "done"
    assert build_week_view([p], [w], ws, today)["totals"]["done_tss"] == 45


# Missed ---------------------------------------------------------------------
def test_missed_effect_each_choice_before_confirm():
    assert pa.missed_effect(168, 255, 15, "skip") == "Week effect: done 168 of 255 target · −15 TSS planned"
    assert "+15 TSS" in pa.missed_effect(168, 255, 15, "log")
    assert "moves" in pa.missed_effect(168, 255, 15, "move")


def test_day_loads_show_each_days_load():
    ws = date(2026, 12, 14)
    out = pa.day_loads(ws, {date(2026, 12, 19): 74}, {}, days=14)
    assert len(out) == 14
    assert next(x for x in out if x["date"] == "2026-12-19") == {"date": "2026-12-19", "label": "Sat 19 Dec", "tss": 74}
    assert next(x for x in out if x["date"] == "2026-12-21")["tss"] == 0


def test_reason_vocab():
    assert pa.SHORT_REASONS == ("tired", "time", "pain", "weather")
    assert pa.SKIP_REASONS == ("sick", "travel", "coach_changed", "other")


# Endpoints (in-process) ------------------------------------------------------
class _FakeSession:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def commit(self): pass
    def refresh(self, row): pass
    def get(self, *a): return None


def _row(uid, wid=None):
    from backend.models import PlannedSession
    return PlannedSession(id=uuid4(), user_id=uid, planned_date=date(2026, 12, 17), session_type="run", name="Tempo",
                          status="done_auto", matched_workout_id=wid, structure=None, count_as_done=False,
                          excluded_workout_ids=None, short_reason=None)


def _client(as_user, monkeypatch, row):
    import backend.main as m
    as_user(row.user_id)
    monkeypatch.setattr(m, "Session", _FakeSession)
    monkeypatch.setattr(m, "_get_planned_session_or_404", lambda s, pid, u: row)
    return TestClient(app)


def test_partial_endpoint_keep_and_count_as_done(as_user, monkeypatch):
    row = _row(uuid4(), uuid4())
    c = _client(as_user, monkeypatch, row)
    r = c.post(f"/api/planned-sessions/{row.id}/partial", json={"action": "count_as_done", "short_reason": "tired"})
    assert r.status_code == 200 and r.json()["count_as_done"] is True and r.json()["short_reason"] == "tired"
    r = c.post(f"/api/planned-sessions/{row.id}/partial", json={"action": "keep"})
    assert r.json()["count_as_done"] is False and r.json()["short_reason"] is None


def test_partial_endpoint_validation(as_user, monkeypatch):
    row = _row(uuid4(), uuid4())
    c = _client(as_user, monkeypatch, row)
    assert c.post(f"/api/planned-sessions/{row.id}/partial", json={"action": "keep", "short_reason": "bored"}).status_code == 422
    assert c.post(f"/api/planned-sessions/{row.id}/partial", json={"action": "nope"}).status_code == 422
    row.matched_workout_id = None
    assert c.post(f"/api/planned-sessions/{row.id}/partial", json={"action": "keep"}).status_code == 409


def test_unlink_remembers_workout_so_matcher_skips_it(as_user, monkeypatch):
    wid = uuid4()
    row = _row(uuid4(), wid)
    c = _client(as_user, monkeypatch, row)
    r = c.post(f"/api/planned-sessions/{row.id}/unmatch")
    assert r.status_code == 200 and r.json()["matched_workout_id"] is None
    assert row.excluded_workout_ids == [str(wid)]


def test_separate_session_unlinks(as_user, monkeypatch):
    wid = uuid4()
    row = _row(uuid4(), wid)
    c = _client(as_user, monkeypatch, row)
    r = c.post(f"/api/planned-sessions/{row.id}/separate")
    assert r.status_code == 200 and row.matched_workout_id is None and row.status == "planned"


def test_skip_with_each_reason(as_user, monkeypatch):
    row = _row(uuid4())
    c = _client(as_user, monkeypatch, row)
    for reason in pa.SKIP_REASONS:
        assert c.post(f"/api/planned-sessions/{row.id}/skip", json={"reason": reason}).json()["skip_reason"] == reason


def test_anonymous_gets_401():
    assert TestClient(app).post(f"/api/planned-sessions/{uuid4()}/partial", json={"action": "keep"}).status_code == 401


def test_matcher_honours_unlink_exclusion():
    src = (ROOT / "backend/services/plan_matching.py").read_text()
    assert "excluded_workout_ids" in src


# Today: nothing missed before midnight Bangkok ---------------------------------
def test_today_never_missed():
    from backend.services.plan_match_payload import is_missed_planned
    t = date(2026, 12, 20)
    p = NS(planned_date=t, status="planned", session_type="run", matched_workout_id=None)
    assert is_missed_planned(p, t) is False
    assert is_missed_planned(NS(planned_date=date(2026, 12, 19), status="planned", session_type="run", matched_workout_id=None), t) is True


# Drawer markup ----------------------------------------------------------------
@pytest.mark.skipif(not NODE, reason="node not installed")
def test_moved_drawer_markup():
    d = dict(plannedId="p", planName="Easy 35 min", date="2026-12-16",
             action=dict(state="done", moved=True, plan_label="Tue 15 Dec", planned_date="2026-12-15",
                         match_reason="Matched by type (easy) and duration (38 vs 35 min), one day later."))
    h = call("SessionDrawerView.body('run', %s)" % json.dumps(d))
    assert "Counts for</b> Easy 35 min planned <b>Tue 15 Dec</b>." in h
    assert "one day later" in h
    assert "Not this plan · unlink" in h and "Match another plan…" in h


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_partial_drawer_markup():
    a = dict(state="partial", total=dict(text="35 min of 1 h 00 · 45 of 78 TSS"), short_reasons=list(pa.SHORT_REASONS))
    h = call("SessionDrawerView.body('run', %s)" % json.dumps(dict(plannedId="p", planName="Tempo", action=a)))
    assert "35 min of 1 h 00 · 45 of 78 TSS" in h
    assert "Why cut short?" in h
    for r in pa.SHORT_REASONS:
        assert ">%s<" % r in h
    for act in ("count-done", "unlink", "keep-partial"):
        assert 'data-sd-act="%s"' % act in h
    assert h.index("Count as done") < h.index("Unlink") < h.index("Keep as partial")


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_missed_drawer_markup():
    a = dict(state="missed", skip_reasons=list(pa.SKIP_REASONS),
             days=[dict(date="2026-12-19", label="Sat 19 Dec", tss=74), dict(date="2026-12-21", label="Mon 21 Dec", tss=0)],
             effects={"log": "L-fx", "move": "M-fx", "skip": "Week effect: done 168 of 255 target · −15 TSS planned"})
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(dict(name="Plyo", date="2026-12-18", action=a)))
    assert "Log it" in h and "Move to…" in h and "Skip…" in h
    assert "Sat 19 Dec · 74 TSS" in h and "Mon 21 Dec · free" in h
    assert "L-fx" in h and "M-fx" in h and "−15 TSS planned" in h
    assert "coach changed" in h and "sick" in h and "travel" in h


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_instead_of_actions():
    a = dict(state="instead_of", name="Long run 16 km")
    h = call("SessionDrawerView.body('run', %s)" % json.dumps(dict(plannedId="p", planName="Long run 16 km", action=a)))
    assert "Move Long run 16 km to another day…" in h and "It was a separate session" in h


def test_controller_refreshes_without_reload():
    assert "plan:changed" in CTRL
    for act in ("keep-partial", "count-done", "separate", "move-day", "log-it", "skip-plan"):
        assert "'%s'" % act in CTRL
    assert "/partial" in CTRL and "/separate" in CTRL and "/drawer" in CTRL
