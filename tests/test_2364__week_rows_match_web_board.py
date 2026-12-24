"""#2364: the phone Home's seven rows are the web Week board's sessions, states and titles.

Seeded SQLite, in-process (no live HTTP). The phone reads bundle["week"]; the web board reads week_payload.
"""
import json
import re
import subprocess
import uuid
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from backend.models import PlannedSession
from backend.services import mobile_bundle as mb
from backend.services import revamp_home as rh
from backend.services.week_view import day_title, week_payload
from tests import _sqlite_seed__2128 as seedmod

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 16)
MON = date(2026, 12, 14)
UID = uuid.uuid4()


@pytest.fixture(autouse=True)
def _light_home():
    with patch.object(rh, "week_planned_over_ceiling", return_value=None), \
            patch.object(rh, "_v4_kpi_trends", return_value={"ctl": [], "atl": [], "tsb": []}), \
            patch("backend.services.training_load._tss_rows", return_value={}), \
            patch.object(rh, "build_form", return_value={"ctl": 0, "atl": 0, "tsb": 0, "line": ""}):
        yield


@pytest.fixture()
def db():
    e = seedmod.make_engine()
    e.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-16 08:00:00")
    seedmod.seed(e, UID, MON, n_exercises=3)
    with Session(e) as s:
        s.add(PlannedSession(id=uuid.uuid4(), user_id=UID, planned_date=date(2026, 12, 18), name="Long run",
                             session_type="run", status="draft", structure={"run_subtype": "longrun"}))
        s.commit()
    return e


def test_day_title_wording():  # AC: titles come from the server
    base = {"date": "2026-12-19", "items": [], "ghosts": []}
    assert day_title({**base, "blocked": {"text": "Travel · no training"}}, has_draft=False, today=TODAY) == "Travel · no training"
    assert day_title({**base, "recovery": {"race_name": "Adda", "day": 2, "of": 5}}, has_draft=False, today=TODAY) == "Recovery after Adda · day 2 of 5"
    assert day_title({**base, "items": [{"kind": "race", "name": "Bangsaen21"}]}, has_draft=False, today=TODAY) == "Bangsaen21"
    assert day_title(base, has_draft=False, today=TODAY) == "Free day"
    assert day_title({**base, "is_preferred_rest": True}, has_draft=False, today=TODAY) == "Rest day"
    assert day_title({**base, "date": "2026-12-10"}, has_draft=False, today=TODAY) == "Nothing done"
    assert day_title(base, has_draft=True, today=TODAY) is None  # a drafted day is never "Rest day"


def test_bundle_week_equals_web_week_board(db):  # AC: same sessions, states, titles for the same day
    with Session(db) as s:
        bundle = mb.build_bundle(s, UID, today=TODAY)
        web = week_payload(UID, MON, session=s, today=TODAY)
    phone = bundle["week"]["this_week"]
    assert [d["title"] for d in phone["days"]] == [d["title"] for d in web["days"]]
    assert [(d["date"], [(i["id"], i["status"]) for i in d["items"]]) for d in phone["days"]] == \
        [(d["date"], [(i["id"], i["status"]) for i in d["items"]]) for d in web["days"]]
    assert [x["id"] for x in phone["drafts"]] == [x["id"] for x in web["drafts"]]
    thu = next(d for d in phone["days"] if d["date"] == "2026-12-18")
    assert thu["title"] is None  # drafted, so not "Rest day"
    assert any(x["planned_date"] == "2026-12-18" and x["status"] == "draft" for x in phone["drafts"])


def test_phone_rows_node_parity(db):  # AC: the phone's seven rows == the web board for the same day
    with Session(db) as s:
        bundle = json.loads(json.dumps(mb.build_bundle(s, UID, today=TODAY), default=str))
        web = week_payload(UID, MON, session=s, today=TODAY)
    code = ("const F=require(process.argv[1]);const p=JSON.parse(require('fs').readFileSync(0,'utf8'));"
            "console.log(JSON.stringify(F.weekRows(p,process.argv[2])))")
    out = subprocess.run(["node", "-e", code, str(ROOT / "frontend/js/m/format.js"), TODAY.isoformat()],
                         input=json.dumps(bundle), capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    rows = json.loads(out.stdout)
    assert len(rows) == 7
    for r in rows:
        w = next((d for d in web["days"] if d["date"] == r["date"]), None)
        if w is None:
            continue
        want = [i["id"] for i in w["items"]] + [x["id"] for x in web["drafts"] if x["planned_date"] == r["date"]]
        assert [x["id"] for x in r["sessions"]] == want, r["date"]
        assert r["title"] == (w["title"] or "")
    assert any(x.get("draft") for r in rows for x in r["sessions"])


def test_static_contract():  # AC: four tabs, deletions, offline shell, bundle only
    html = (ROOT / "frontend/pages/m-shell.html").read_text()
    tabs = re.findall(r'data-tab="(\w+)"', html)
    assert tabs == ["home", "log", "gym", "more"]
    assert 'id="m-badge-log"' in html and "<svg" in html
    for gone in ("today", "week", "race"):
        assert not (ROOT / f"frontend/js/m/{gone}.js").exists()
        assert f"/js/m/{gone}.js" not in html
        assert f"/js/m/{gone}.js" not in (ROOT / "frontend/sw.js").read_text()
    assert "/js/m/home.js" in html and "/js/m/home.js" in (ROOT / "frontend/sw.js").read_text()
    js = (ROOT / "frontend/js/m/home.js").read_text()
    assert "MStore.getBundle()" in js and "fetch(" not in js
    for key in ("what_now", "race_day", "data-m-tile", "MSync.enqueue", "weekRows", "Draft", "waiting"):
        assert key in js or key.lower() in js.lower(), key
    shell = (ROOT / "frontend/js/m/shell.js").read_text()
    assert '"/m/week"' not in shell and "/m/week" in shell  # redirect only
    assert "/m/more" in shell


def test_shell_routes_serve(db):  # AC: /m, /m/today, /m/week, /m/body, /m/race all open the shell
    from fastapi.testclient import TestClient

    from backend.main import app

    c = TestClient(app)
    for path in ("/m", "/m/today", "/m/week", "/m/body", "/m/race"):
        r = c.get(path, cookies={"device_session": "x"}, follow_redirects=False)
        assert r.status_code == 200 and "m-main" in r.text, path
