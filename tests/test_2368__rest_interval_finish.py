"""#2368: rest end (17s), interval/EMOM (17g), finish (17h). In-process (TestClient / node), test user only."""
from __future__ import annotations

import re
import subprocess
import uuid
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import PlannedSession, User, Workout

ROOT = Path(__file__).resolve().parents[1]
JS = lambda n: (ROOT / "frontend/js/m" / n).read_text()  # noqa: E731
DAY = date(2026, 12, 16)


def test_node_suites_pass():  # AC: 6-round 40/20 locked 2 min within 1 s; finish tallies
    out = subprocess.run(["node", "--test", "tests/frontend/gym-interval-timer-2368.test.mjs",
                          "tests/frontend/gym-finish-2368.test.mjs", "tests/js/test_m_timer.mjs"],
                         cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "fail 0" in out.stdout and "skipped 0" in out.stdout


def test_rest_end_screen_has_cues_and_actions():  # AC rest end: sound, lime flash, vibration, next set, +15 s, +1 set
    js = JS("gym.js")
    for needle in ("restEndHtml", "Time\\u2019s up", "Up next", "+15 s", "+1 set", "switchCue(880)", "gs-flash"):
        assert needle in js, needle
    assert "navigator.vibrate" in JS("timer.js")


def test_interval_screen_ring_next_round_pause():  # AC intervals: ring, current/next, one round more or less, pause
    js = JS("gym.js")
    for needle in ("mg-ring", "mg-next-ex", "−1 round", "+1 round", "Pause", "mg-clock-phase", "seconds left"):
        assert needle in js, needle
    assert "MTimer.emomSteps" in js and "MTimer.intervalSteps" in js  # EMOM uses the same screen
    assert "setInterval" not in js[js.index("function startClock"):js.index("function reducedMotion")]  # time from start times


def test_finish_screen_content():  # AC finish: time, sets, volume, sections, RPE 1-10 labelled, note, Save session, TSS after sync
    js = JS("gym.js")
    for needle in ("TIME", "SETS", "VOLUME", "Sections", "RPE_WORDS", "[1, 2, 3, 4, 5, 6, 7, 8, 9, 10]", "m-note", "Save session",
                   "TSS is worked out by the server after sync"):
        assert needle in js, needle
    assert "Waiting to sync" not in js and "m-sync-line" not in js  # no "syncs later" line when nothing waits
    assert "TSS est." not in js[js.index("function renderFinish"):js.index("function rebuild")]  # no made-up TSS tile


def test_reduced_motion_and_sound_setting():  # AC flash/motion off with reduced motion; sound follows More
    js, css = JS("gym.js"), (ROOT / "frontend/css/m-v3.css").read_text()
    assert "prefers-reduced-motion: reduce" in js and "if (reducedMotion()) return;" in js
    assert re.search(r"prefers-reduced-motion: reduce\) \{[^}]*\.gs-flash \{ display: none", css)
    assert 'getMeta("gym-sound")' in js and "eng.muted = !ctx.sound" in js
    more = JS("more.js")
    assert "m-sound-toggle" in more and 'setMeta("gym-sound"' in more


def test_phone_does_no_maths_and_uses_format_js():  # AC: formatting uses m/format.js; no TSS on the phone
    js = JS("gym.js")
    assert "MFormat.volume" in js and "MFormat.minutes" in js and "MFormat.prettyDay" in js
    assert "toFixed" not in js and not (ROOT / "frontend/js/m/tss.js").exists()


def test_touch_targets_and_type_floor():  # AC 44 px, 54 px gym actions, no text under 12 px
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    block = css[css.index("/* #2368"):]
    for v in re.findall(r"font-size:\s*([\d.]+)px", block):
        assert float(v) >= 12, v
    assert re.search(r"\.gs-btn \{[^}]*min-height: 54px", block)
    assert re.search(r"\.gs-rpe button \{[^}]*min-height: 44px", block)


def test_offline_precache_and_no_fetch():  # AC works from the cached bundle
    sw = (ROOT / "frontend/sw.js").read_text()
    for f in ("gym.js", "gym-session.js", "format.js", "timer.js", "more.js"):
        assert "/js/m/" + f in sw
    assert "fetch(" not in JS("gym.js")


def test_old_markup_removed():  # "delete the markup it replaces"
    js = JS("gym.js")
    for gone in ("m-finish-tiles", "m-sync-now", "m-future", "mg-clock-btns", "CHANGED FROM THE PLAN", "HOW HARD WAS IT"):
        assert gone not in js, gone
    assert ".mg-clock" not in (ROOT / "frontend/css/m-gym.css").read_text()


def test_asset_versions_are_stamped():
    out = subprocess.run(["python", "scripts/stamp_asset_versions.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2368-{uid.hex[:8]}"))
        s.commit()
    as_user(uid)
    yield uid, TestClient(app)
    with Session(engine) as s:
        for m in (PlannedSession, Workout):
            s.query(m).filter(m.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def test_saved_session_has_server_tss_sets_and_plan_link(env):  # AC: same sets + server TSS, linked to its plan
    uid, c = env
    with Session(engine) as s:
        p = PlannedSession(user_id=uid, planned_date=DAY, session_type="strength", name="Light", plan_source="mine", status="planned")
        s.add(p)
        s.commit()
        pid = str(p.id)
    ex = [{"name": "Squat", "section": "main", "sets": [{"reps": 5, "kg": 60, "done_reps": 5, "done_kg": 60, "done_at": "2026-12-16T10:00:00Z"}]}]
    op = {"client_mutation_id": str(uuid.uuid4()), "kind": "strength.log_session", "base_version": None,
          "created_at": "2026-12-16T10:00:00+00:00",
          "payload": {"session_id": pid, "date": DAY.isoformat(), "exercises": ex, "duration_seconds": 2280, "session_rpe": 6, "notes": "felt ok"}}
    r = c.post("/api/mobile/sync", json={"ops": [op]})
    assert r.status_code == 200, r.text
    res = r.json()["ops"][0]
    assert res["status"] == "ok", res
    assert "tss" in res["record"]  # the server answers; the phone never computes it
    with Session(engine) as s:
        p = s.get(PlannedSession, uuid.UUID(pid))
        w = s.get(Workout, p.matched_workout_id)
        assert str(w.id) == res["record"]["workout_id"] and w.session_effort == 6 and w.remarks == "felt ok"
        assert w.exercises_json and w.exercises_json[0]["sets"][0]["done_reps"] == 5
