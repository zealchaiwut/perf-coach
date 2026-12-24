"""#2366: phone Gym pick (17e) and resume sheet (17k). In-process (TestClient / node), test user only."""
from __future__ import annotations

import json
import subprocess
import uuid
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import User, WorkoutTemplate
from backend.services import mobile_bundle as mb

ROOT = Path(__file__).resolve().parents[1]
V2 = {"schema_version": 2, "kind": "strength", "sections": [
    {"type": "straight", "name": "Main", "params": {"rest_s": 90}, "exercises": [{"name": "Squat", "sets": [{"reps": 5, "kg": 60}] * 3}]}]}


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2366-{uid.hex[:8]}"))
        s.add(WorkoutTemplate(user_id=uid, name="Tpl A", exercises=[], session_v2=V2, session_type="strength"))
        s.commit()
    as_user(uid)
    yield uid, TestClient(app)
    with Session(engine) as s:
        s.query(WorkoutTemplate).filter(WorkoutTemplate.user_id == uid).delete()
        s.query(User).filter(User.id == uid).delete()
        s.commit()


def _node(code, *args):
    out = subprocess.run(["node", "-e", code, *args], capture_output=True, text=True, timeout=30, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_bundle_templates_use_session_v2(env):  # AC: templates use the same session_v2 reader as planned sessions
    uid, _ = env
    with Session(engine) as s:
        b = json.loads(json.dumps(mb.build_bundle(s, uid, today=date.today()), default=str))
    t = b["gym"]["templates"][0]
    assert t["name"] == "Tpl A" and t["session_v2"]["sections"][0]["exercises"][0]["name"] == "Squat"
    code = ("const S=require('./frontend/js/m/gym-session.js');const t=JSON.parse(process.argv[1]);"
            "const s=S.buildSections(t);console.log(JSON.stringify([s.length,S.estimateMinutes(t)>0,S.setCount(s[0],0)]))")
    assert _node(code, json.dumps(t)) == [1, True, 3]


def test_resume_summary_for_sheet():  # AC: resume sheet content: paused time, done, sets saved of total, where
    code = ("const S=require('./frontend/js/m/gym-session.js');const R=require('./frontend/js/m/gym-resume.js');"
            "const sess={id:'x',name:'Light strength',exercises:[{name:'Split squat',section_id:1,section_title:'Superset A',section_format:'superset',pair_label:'A1',section_rounds:2,sets:[{reps:8}]},"
            "{name:'Calf',section_id:1,section_title:'Superset A',section_format:'superset',pair_label:'A2',section_rounds:2,sets:[{reps:8}]}]};"
            "const r={};S.recordSet(r,0,0,{reps:8},1000);S.recordSet(r,1,0,{reps:8},1000);"
            "const st={started_at:0,results:r,saved_at:768000};R.snapshot(st,sess,768000);const m=R.summary(st,sess,900000);"
            "console.log(JSON.stringify([m.sets_saved,m.total_sets,m.where_title,m.next_line,m.badge]))")
    assert _node(code) == [2, 4, "Superset A · round 2 of 2", "next: A1 Split squat · set 2", "A"]


def test_format_helpers_for_pick():  # AC: formatting uses m/format.js
    code = ("const F=require('./frontend/js/m/format.js');const p={log:{weeks:[{entries:[{id:1,date:'2026-12-10',type:'strength',display_name:'Old'},"
            "{id:2,date:'2026-12-12',type:'run'},{id:3,date:'2026-12-20',type:'strength',display_name:'New'}]}]}};"
            "console.log(JSON.stringify([F.lastStrength(p,3).map(e=>e.id),F.minutes(1740),F.shortDay('2026-12-10')]))")
    assert _node(code) == [[3, 1], "29 min", "Thu 10"]


def _js():
    return (ROOT / "frontend/js/m/gym.js").read_text()


def test_static_contract_pick():  # AC: pick order, bundle only, one reader, old start screen removed, no write before Start
    js = _js()
    assert "showStart" not in js and "mg-start-btn" not in js
    pick = js[js.index("function showPick"):js.index("function startWith")]
    for key in ("PLANNED", "TEMPLATES", "Free session", "40/20 timer", "LAST SESSIONS", "Offline ready"):
        assert key in pick, key
    assert pick.index("PLANNED") < pick.index("TEMPLATES") < pick.index("Free session") < pick.index("LAST SESSIONS")
    for banned in ("MStore.set", "persist(", "MSync", "fetch("):
        assert banned not in pick, banned
    mount = js[js.index("  function mount()"):js.index("  function savedSession") if False else js.index("/* ── pick (board 17e)")]
    for banned in ("MStore.set", "persist(", "MSync", "fetch(", "clearSession"):
        assert banned not in mount, banned
    assert "persist()" in js[js.index("function begin"):js.index("function startAwake")]


def test_static_contract_resume():  # AC: sheet with Resume / Finish early (save N sets) / Discard asks again; Gym only
    js = _js()
    sheet = js[js.index("function showResume"):js.index("function finishEarly")]
    for key in ("Resume", "Finish early", "save ", "Discard session", "(asks again)", "Yes, discard", "disabled"):
        assert key in sheet, key
    assert "offerResume" in js and "m-resume-bar" in js  # other tabs keep the one-line bar
    shell = (ROOT / "frontend/js/m/shell.js").read_text()
    assert 'if (r === "gym") MGym.mount();' in shell


def test_css_touch_and_text_floor():  # AC: 44 px targets, main gym actions 54 px, no text under 12 px
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    part = css[css.index("#2366"):]
    assert "min-height: 54px" in part and "min-height: 56px" in part
    import re
    for size in re.findall(r"font-size: ([\d.]+)px", part):
        assert float(size) >= 12, size
