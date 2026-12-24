"""#2369: More (17o), Sync log (17p), install (17q), device name. In-process (TestClient / node), test user only."""
from __future__ import annotations

import subprocess
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import DeviceSession, PlannedSession, User, Workout

ROOT = Path(__file__).resolve().parents[1]
JS = lambda n: (ROOT / "frontend/js/m" / n).read_text()  # noqa: E731


def test_node_suites_pass():  # AC: no empty card (push off / installed / not installable / changes waiting), choices, device name
    out = subprocess.run(["node", "--test", "tests/frontend/more-cards-2369.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "fail 0" in out.stdout and "skipped 0" in out.stdout


def test_body_js_deleted_and_chart_lives_in_more():  # AC: weight trend kept below the history, then body.js deleted
    assert not (ROOT / "frontend/js/m/body.js").exists()
    for f in ("pages/m-shell.html",):
        assert "body.js" not in (ROOT / "frontend" / f).read_text()
    assert "body.js" not in (ROOT / "frontend/sw.js").read_text()
    more = JS("more.js")
    assert more.index("historyHtml(bundle) + trendHtml(bundle)") > 0 and "8 weeks" in more


def test_more_board_content_and_no_phone_maths():  # AC: history, sync, app settings, install, web app, sign out w/ warning
    more = JS("more.js")
    for needle in ("CHECK-IN HISTORY", "SYNC", "Sync now", "Sync log", "Gym sounds and flash", "Notify when a new run syncs",
                   "Open the full web app", "Sign out of this phone", "waiting to sync"):
        assert needle in more, needle
    assert "fetch(\"/api/mobile/bundle" not in more
    outside_chart = more[:more.index("function chartSvg")] + more[more.index("function historyHtml"):]
    assert "Math." not in outside_chart and "reduce(" not in more  # no data maths on the phone (the chart only scales pixels)
    assert "MFormat.weight" in more and "MFormat.megabytes" in more


def test_precache_and_shell_scripts():  # AC: airplane mode works from the cached bundle
    sw = (ROOT / "frontend/sw.js").read_text()
    html = (ROOT / "frontend/pages/m-shell.html").read_text()
    for f in ("more.js", "sync-log.js", "install.js", "device-name.js"):
        assert "/js/m/" + f in sw and "/js/m/" + f + "?v=" in html


def test_asset_versions_are_stamped():
    out = subprocess.run(["python3", "scripts/stamp_asset_versions.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_type_floor_and_touch_targets_in_css():  # AC: >= 12 px text, >= 44 px targets
    import re
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    block = css[css.index("/* #2369"):]
    for v in re.findall(r"font-size:\s*([\d.]+)px", block):
        assert float(v) >= 12, v
    assert re.search(r"\.m-btn \{[^}]*min-height: 44px", block)


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2369-{uid.hex[:8]}"))
        s.commit()
    as_user(uid)
    yield uid, TestClient(app)
    with Session(engine) as s:
        for m in (DeviceSession, PlannedSession, Workout):
            s.query(m).filter(m.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def test_remember_device_stores_the_sent_name(env):  # AC: new sign-ins send a useful name, not Phone
    uid, c = env
    r = c.post("/api/auth/remember-device", json={"label": "Android · Chrome"})
    assert r.status_code == 200 and r.json()["label"] == "Android · Chrome"
    assert [d["label"] for d in c.get("/api/mobile/devices").json()["devices"]] == ["Android · Chrome"]


def test_rename_device_in_settings(env):  # AC: the user can rename a device in web Settings
    uid, c = env
    made = c.post("/api/auth/remember-device", json={"label": "Android · Chrome"})
    did, csrf = made.json()["id"], {"X-CSRF-Token": made.json()["csrf"]}
    r = c.patch(f"/api/mobile/devices/{did}", json={"label": "  Pixel 8  "}, headers=csrf)
    assert r.status_code == 200 and r.json()["label"] == "Pixel 8"
    assert [d["label"] for d in c.get("/api/mobile/devices").json()["devices"]] == ["Pixel 8"]
    assert c.patch(f"/api/mobile/devices/{did}", json={"label": "  "}, headers=csrf).status_code == 422
    assert c.patch("/api/mobile/devices/not-a-uuid", json={"label": "x"}, headers=csrf).status_code == 400
    assert c.patch(f"/api/mobile/devices/{uuid.uuid4()}", json={"label": "x"}, headers=csrf).status_code == 404
    assert "Rename" in (ROOT / "frontend/js/settings-profile.js").read_text()


def test_rename_cannot_touch_another_users_device(env):
    uid, c = env
    other = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=other, name=f"t2369-{other.hex[:8]}"))
        s.flush()
        row = DeviceSession(user_id=other, token_hash=uuid.uuid4().hex + uuid.uuid4().hex, label="Theirs")
        s.add(row)
        s.commit()
        did = str(row.id)
    try:
        assert c.patch(f"/api/mobile/devices/{did}", json={"label": "Mine"}).status_code == 404
        with Session(engine) as s:
            assert s.get(DeviceSession, uuid.UUID(did)).label == "Theirs"
    finally:
        with Session(engine) as s:
            s.query(DeviceSession).filter(DeviceSession.user_id == other).delete()
            s.query(User).filter(User.id == other).delete()
            s.commit()


def test_bundle_carries_server_trend_for_eight_weeks(env):  # AC: weight trend chart reads server numbers
    from backend.models import WeightEntry

    uid, c = env
    today = date(2026, 12, 24)
    with Session(engine) as s:
        for i in (0, 3, 10, 30, 54, 70):
            s.add(WeightEntry(user_id=uid, entry_date=today - timedelta(days=i), weight_kg=90 - i * 0.05))
        s.commit()
    from backend.services.mobile_bundle import build_bundle

    with Session(engine) as s:
        b = build_bundle(s, uid, today=today)
    w = b["body"]["weeks8"]
    assert [r["date"] for r in w] == sorted(r["date"] for r in w)
    assert w[0]["date"] >= (today - timedelta(days=55)).isoformat() and len(w) == 5  # the 70-day-old one is outside 8 weeks
    assert all("trend_kg" in r for r in w)


def test_conflict_is_offered_both_choices_and_resolves_to_sent(env):  # AC test user: a conflict resolved from Sync log, each choice
    uid, c = env
    d1, d2 = date(2026, 12, 21), date(2026, 12, 22)
    with Session(engine) as s:
        p = PlannedSession(user_id=uid, planned_date=d2, session_type="strength", name="Light", plan_source="mine", status="planned")
        s.add(p)
        s.commit()
        pid = str(p.id)

    def op(extra=None):
        payload = {"session_id": pid, "planned_date": d1.isoformat(), "date": d1.isoformat(),
                   "exercises": [{"name": "Squat", "section": "main", "sets": [{"reps": 5, "kg": 60, "done_at": "2026-12-21T10:00:00+00:00", "done_reps": 5}]}], **(extra or {})}
        return {"client_mutation_id": str(uuid.uuid4()), "kind": "strength.log_session", "payload": payload}

    first = op()
    r = c.post("/api/mobile/sync", json={"ops": [first]}).json()["ops"][0]
    assert r["status"] == "conflict" and r["reason"] == "plan_moved"
    ids = [x["id"] for x in r["choices"]]
    assert ids == ["save_unplanned", "count_for_new_date"]
    for cid in ids:  # each choice, sent as the phone's resolveConflict does: a NEW mutation carrying the choice
        again = op({"resolution": cid})
        res = c.post("/api/mobile/sync", json={"ops": [again]}).json()["ops"][0]
        assert res["status"] in ("applied", "ok"), (cid, res)
