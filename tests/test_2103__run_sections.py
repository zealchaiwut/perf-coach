"""#2103 run sections in the drawer: plan vs done per section, no per-rep rows."""
import json
import pathlib
import shutil
import subprocess
from types import SimpleNamespace as NS

import pytest

from backend.services import plan_vs_done as pvd

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
CTRL = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
VIEW = "frontend/js/lib/session-drawer-view.js"


def call(expr):
    script = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}};"
              "require(%r);console.log(JSON.stringify(%s))" % (str(ROOT / VIEW), expr))
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout)


V2 = {"sections": [
    {"type": "warmup", "name": "Warm-up", "params": {"minutes": 15, "intensity": "easy"}},
    {"type": "interval", "name": "Main", "params": {"rounds": 6, "work_s": 120, "pace_target": "5:20", "minutes": 20}, "exercises": []},
    {"type": "cooldown", "name": "Cool-down", "params": {"minutes": 10, "intensity": "easy"}},
]}


def plan(v2=V2):
    return NS(session_v2=v2, structure=None)


def lap(i, secs, km, hr):
    return NS(split_index=i, elapsed_time_seconds=secs, duration_seconds=secs, distance_km=km, avg_hr=hr)


def test_done_run_three_cards_one_summary_each():
    laps = [lap(1, 900, 1.6, 130), lap(2, 1200, 4.0, 144), lap(3, 600, 1.2, 120)]
    out = pvd.run_drawer_sections(plan(), laps)
    assert [c["name"] for c in out] == ["Warm-up", "Main · 6 × 2 min", "Cool-down"]
    assert out[1]["target"] == "plan @ 5:20 /km"
    assert out[0]["target"] == "plan 15 min easy"
    assert out[0]["done"]["elapsed"] == "15:00"
    assert all(c["done"] and c["done"]["avg_pace"] for c in out)
    assert "rows" not in out[0] and "laps" not in out[0]


def test_under_plan_flag():
    out = pvd.run_drawer_sections(plan(), [lap(1, 600, 1.0, 130), lap(2, 1200, 4.0, 144), lap(3, 600, 1.2, 120)])
    assert out[0]["done"]["under_plan"] is True


def test_planned_run_header_only():
    out = pvd.run_drawer_sections(plan(), None)
    assert len(out) == 3 and all(c["done"] is None for c in out)


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_view_renders_chip_and_note():
    sec = [{"name": "Main · 6 × 2 min", "target": "plan @ 5:20 /km", "kind": "interval",
            "done": {"elapsed": "31:05", "distance_km": 4.0, "avg_pace": "7:56 /km", "avg_hr": 144, "under_plan": True}},
           {"name": "Warm-up", "target": "plan 15 min easy", "kind": "warmup",
            "done": {"elapsed": "16:40", "distance_km": 3.0, "avg_pace": "9:35 /km", "avg_hr": 130, "under_plan": False}}]
    h = call("SessionDrawerView.runSections(%s)" % json.dumps(sec))
    assert "Sections · plan vs done" in h
    assert "Per-rep detail lives in Laps and Effort below." in h
    assert "31:05 · 4 km · 7:56 /km · 144 bpm" in h and "sd-set low" in h and "sd-set ok" in h
    assert h.count(">Done<") == 2


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_planned_cards_header_only_in_view():
    h = call("SessionDrawerView.runSections(%s)" % json.dumps([{"name": "Warm-up", "target": "plan 15 min easy", "kind": "warmup", "done": None}]))
    assert "Warm-up" in h and ">Done<" not in h and "sd-ex" not in h


def test_old_renderers_removed():
    assert "sectionsFromStructure" not in CTRL
    assert "<th>Rep</th>" not in CTRL
