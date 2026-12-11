"""#2115 strength drawer always builds the board (tiles, planned chips, empty state) and carries plan_match."""
import json
import pathlib
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from backend.services import strength_sections as ss

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


def _plan():
    def sec(t, n, exs, **p):
        return {"type": t, "name": n, "params": p, "exercises": exs}
    return {"schema_version": 2, "kind": "plyo", "target_rpe": 6, "sections": [
        sec("straight", "Plyo", [{"name": "Pogo hops", "sets": [{"reps": 10}] * 3},
                                 {"name": "Heavy calf raise", "sets": [{"reps": 12, "kg": 40}] * 3}], rest_s=60)]}


def _w():
    import datetime, uuid
    return SimpleNamespace(duration_seconds=29 * 60, session_effort=5, tss=12.0, user_id=1,
                           workout_date=datetime.date(2026, 12, 10), id=uuid.uuid4())


def test_board_planned_state_when_nothing_logged():
    b = ss.build_board(None, _w(), None, _plan(), 30)
    assert b["state"] == "planned"
    t = {x["label"]: x for x in b["tiles"]}
    assert t["Time"]["value"] == "29 min" and t["Volume"]["value"] == "—"
    assert t["Sets"]["value"] == "— of 6" and t["RPE"]["value"] == "5" and t["TSS"]["value"] == "12"
    assert b["sections"] and all(c["status"] == "planned" for r in b["sections"][0]["rows"] for c in r["chips"])
    assert b["last3"] is None


def test_board_empty_state_without_plan():
    b = ss.build_board(None, _w(), None, None)
    assert b["state"] == "empty" and b["sections"] == []
    assert [x["label"] for x in b["tiles"]] == ["Time", "Volume", "Sets", "RPE", "TSS"]


def _run(js):
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, cwd=ROOT, check=True)
    return out.stdout


@pytest.mark.skipif(not NODE, reason="node missing")
def test_view_planned_and_empty_markup():
    pre = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s)}};"
           "require('./frontend/js/lib/session-drawer-view.js');const V=global.SessionDrawerView;")
    h = _run(pre + "console.log(V.strengthBoard(%s,''))" % json.dumps(
        {"state": "planned", "sections": ss.build_board(None, _w(), None, _plan(), 30)["sections"]}))
    assert "Not logged yet" in h and 'data-sd-act="log-sets"' in h
    e = _run(pre + "console.log(V.strengthBoard({state:'empty',sections:[]},''))")
    assert "No sets logged" in e and "Log sets" in e


def test_endpoint_always_builds_board_and_plan_match():
    src = (ROOT / "backend/main.py").read_text()
    i = src.index("def get_workout(workout_id")
    j = src.index("def get_workout_full")
    body = src[i:j]
    assert 'data["plan_match"]' in body
    assert "if logged_v2 else None" not in body
