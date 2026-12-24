"""#2367: phone Gym set logging (17f), outline (17l), swap (17m). In-process (TestClient / node), test user only."""
from __future__ import annotations

import json
import re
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
from backend.services import plates

ROOT = Path(__file__).resolve().parents[1]
V2 = {"schema_version": 2, "kind": "strength", "sections": [
    {"type": "superset", "name": "Superset A", "params": {"rounds": 2, "rest_s": 60}, "exercises": [
        {"name": "Split squat", "sets": [{"reps": 6, "kg": 22.5, "side": "each"}] * 2},
        {"name": "Calf raise", "sets": [{"reps": 12, "rpe": 7}] * 2}]},
    {"type": "straight", "name": "Heavy", "params": {"rest_s": 90}, "exercises": [
        {"name": "Back squat", "sets": [{"reps": 5, "kg": 60}] * 2}]}]}


@pytest.fixture
def env(as_user):
    from backend.main import app

    uid = uuid.uuid4()
    with Session(engine) as s:
        s.add(User(id=uid, name=f"t2367-{uid.hex[:8]}"))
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


SESS = json.dumps({"id": "x", "name": "Light", "session_v2": V2})
HEAD = "const S=require('./frontend/js/m/gym-session.js');const t=JSON.parse(process.argv[1]);"


def test_plate_line_one_owner():  # AC set logging: the plate line for barbell lifts
    assert plates.plate_line(22.5) == "20 bar + 1.25 kg each side"
    assert plates.plate_line(20) == "20 kg bar only"
    assert plates.plate_line(15) is None
    assert plates.is_barbell("Back squat") and not plates.is_barbell("Goblet squat") and not plates.is_barbell("Dumbbell bench press")


def test_bundle_carries_plate_table_and_steps(env):  # AC: phone only shows the bundle; no maths in JS
    uid, _ = env
    with Session(engine) as s:
        g = json.loads(json.dumps(mb.build_bundle(s, uid, today=date.today()), default=str))["gym"]
    assert g["plate_lines"]["22.5"] == "20 bar + 1.25 kg each side"
    assert g["steps"]["kg"] == 2.5 and g["bar_kg"] == 20
    assert "Back squat" not in g["barbell"] or "Split squat" not in g["barbell"]
    assert isinstance(g["barbell"], list)


def test_superset_order_a1_a2_then_rest():  # AC order: A1 -> A2, then rest; one tap per set
    code = HEAD + ("const s=S.buildSections(t)[0];const r={};const seq=[];"
                   "for(let i=0;i<4;i++){const c=S.cursor(s,r);seq.push([c.now.pos,c.now.set,c.next?c.next.pos:null]);S.recordSet(r,s.items[c.now.pos].index,c.now.set,{reps:1});}"
                   "console.log(JSON.stringify([seq,S.cursor(s,r)]))")
    seq, end = _node(code, SESS)
    assert seq == [[0, 0, 1], [1, 0, 0], [0, 1, 1], [1, 1, None]]  # A1, A2, A1, A2 -- one tap each
    assert end is None


def test_straight_sets_go_set_by_set():  # AC order: straight sets rest after each set (cursor goes set 1,2 of the one lift)
    code = HEAD + ("const s=S.buildSections(t)[1];const c=S.cursor(s,{});console.log(JSON.stringify([c.now.pos,c.now.set,c.next.set,c.total]))")
    assert _node(code, SESS) == [0, 0, 1, 2]


def test_rest_rules_in_gym_js():  # AC order: superset rests after the round, straight after each set
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    i = js.index("function startRestAfter")
    body = js[i:i + 900]
    assert 'sec.kind === "superset"' in body and "every(" in body and 'sec.kind === "straight"' in body


def test_edits_replay_swap_add_skip():  # AC: a swap and an undo survive closing the app (state rebuilt from saved edits)
    code = HEAD + ("const e=[{type:'swap',i:0,to:'Reverse lunge'},{type:'add_set',i:2,exercise:'Back squat'},{type:'skip',i:1}];"
                   "const s=S.applyEdits(t,e);const sec=S.buildSections(s);"
                   "console.log(JSON.stringify([s.exercises[0].name,s.exercises[2].sets.length,sec[0].items.length,t.exercises?1:0]))")
    assert _node(code, SESS) == ["Reverse lunge", 3, 1, 0]


def test_undo_and_edits_are_saved_on_the_phone():  # AC: every change saved at once; undo restores
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    assert "ctx.state.ticks" in js and "delete ctx.state.results[k]" in js
    assert js.count("persist()") >= 10
    assert "rebuild()" in js and "edit_log" in js


def test_no_kg_plan_starts_from_last_numbers_and_shows_rpe():  # AC no kg in the plan
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    assert "Number(last.kg)" in js and "MFormat.repsKg(plan.reps, plan.kg, side, plan.rpe)" in js
    code = "const F=require('./frontend/js/m/format.js');console.log(JSON.stringify([F.repsKg(12,0,false,7),F.repsKg(6,22.5,true),F.lastLine({reps:6,kg:20}),F.kg(0)]))"
    assert _node(code) == ["12 · RPE 7", "6 /side · 22.5 kg", "6 @ 20 kg", ""]


def test_swap_candidates_same_muscles_usual_first_and_search():  # AC swap (17m)
    code = ("const W=require('./frontend/js/m/gym-swap.js');"
            "const b={library:[{name:'Split squat',muscles:['quads','glutes']},{name:'Step-up',muscles:['quads']},{name:'Reverse lunge',muscles:['glutes']},{name:'Bench press',muscles:['chest']}],"
            "swap_history:{'split squat':{usual:'Reverse lunge'}}};"
            "const a=W.candidates(b,'Split squat','').rows.map(x=>x.name);const q=W.candidates(b,'Split squat','bench').rows.map(x=>x.name);"
            "console.log(JSON.stringify([a,q]))")
    a, q = _node(code)
    assert a == ["Reverse lunge", "Step-up"] and q == ["Bench press"]


def test_swap_is_this_session_only_unless_chosen():  # AC swap applies to this session unless the user chooses otherwise
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    assert "apply_to_future: false" in js
    assert 'if (choice.future)' in js and '"gym.swap_recorded"' in js
    assert "Only this session" in (ROOT / "frontend/js/m/gym-swap.js").read_text()


def test_outline_has_all_actions():  # AC outline (17l)
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    for needle in ("+ Set", "+ Exercise", "Skip exercise", "data-jump", "Jump", "here", "sets</span>"):
        assert needle in js, needle


def test_no_maths_or_time_formatting_outside_format_js():  # AC: formatting uses m/format.js
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    assert "MFormat.repsKg" in js and "MFormat.lastLine" in js and "MFormat.timeOfDay" in js
    assert "plate_lines" in js and "% 2" not in js and "/ 2" not in js


def test_touch_targets_and_type_floor_in_css():  # AC 44 px, 54 px main actions, no text under 12 px
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    block = css[css.index("/* #2367"):]
    for v in re.findall(r"font-size:\s*([\d.]+)px", block):
        assert float(v) >= 12, v
    assert re.search(r"\.gs-go \{[^}]*min-height: 54px", block)
    assert re.search(r"\.gs-chip \{[^}]*min-height: 44px", block)
    assert re.search(r"\.gs-sb \{[^}]*min-width: 54px; height: 54px", block)


def test_offline_shell_precaches_files():  # AC works from the cached bundle offline
    sw = (ROOT / "frontend/sw.js").read_text()
    for f in ("gym.js", "gym-swap.js", "gym-session.js", "format.js"):
        assert "/js/m/" + f in sw
    js = (ROOT / "frontend/js/m/gym.js").read_text() + (ROOT / "frontend/js/m/gym-swap.js").read_text()
    assert "fetch(" not in js


def test_old_markup_removed():  # "delete the markup it replaces"
    js = (ROOT / "frontend/js/m/gym.js").read_text()
    for gone in ("mg-edit", "headHtml", "supersetHtml", "straightHtml", "setRow(", "nextHtml"):
        assert gone not in js, gone
