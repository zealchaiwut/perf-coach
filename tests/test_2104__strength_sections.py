"""#2104 strength breakdown: section cards, merged set chips, plan-vs-done colours, tiles."""
import json
import pathlib
import shutil
import subprocess

import pytest

from backend.services import strength_sections as ss

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
VIEW = "frontend/js/lib/session-drawer-view.js"
CTRL = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
VIEW_SRC = (ROOT / VIEW).read_text()


def S(reps=None, kg=None, **kw):
    d = {k: v for k, v in dict(reps=reps, kg=kg).items() if v is not None}
    d.update(kw)
    return d


def sec(type_, name, exercises, **params):
    return {"type": type_, "name": name, "params": params, "exercises": exercises}


def ex(name, sets):
    return {"name": name, "sets": sets}


PLAN = {"schema_version": 2, "kind": "strength", "target_rpe": 7, "sections": [
    sec("warmup", "Warm-up", [ex("Arm circles + band pull-apart", [S(15)] * 2), ex("90/90 hip switch", [S(8, side="each")] * 2)], minutes=6),
    sec("straight", "Heavy", [ex("Back squat", [S(5, 70)] * 4), ex("Single-leg RDL", [S(8, 20, side="each")] * 3)], rest_s=120),
    sec("superset", "Superset A", [ex("Bulgarian split squat", [S(8, 16, side="each")] * 3), ex("Heavy calf raise", [S(12, 40)] * 3)], rounds=3),
    sec("interval", "40/20", [ex("Pogo hops", [S(time_s=40)] * 3), ex("Lateral bounds", [S(time_s=40)] * 3)], rounds=6),
    sec("cooldown", "Cool-down", [ex("Calf stretch", [S(time_s=30, side="each")] * 2), ex("Couch stretch", [S(time_s=45, side="each")])], minutes=5),
]}


def logged():
    import copy
    d = copy.deepcopy(PLAN)
    d["sections"][1]["exercises"][0]["sets"] = [S(5, 70)] * 3 + [S(4, 70)]   # one short set
    d["sections"][2]["exercises"][1]["sets"] = [S(12, 40)] * 2 + [S(10, 40)]  # one short set
    return d


def cards():
    return ss.build_sections(logged(), PLAN)


def chips(card_i, row_i):
    return [(c["text"], c["status"]) for c in cards()[card_i]["rows"][row_i]["chips"]]


def test_five_cards_badges_names_meta_in_order():
    c = cards()
    assert [x["badge"] for x in c] == ["WARM-UP", "STRAIGHT SETS", "SUPERSET", "INTERVAL", "COOL-DOWN"]
    assert [x["name"] for x in c] == ["Warm-up", "Heavy", "Superset A", "40/20", "Cool-down"]
    assert [x["meta"] for x in c] == ["6 min", "rest 2:00", "3 rounds", "6 rounds", "5 min"]


def test_row_labels():
    c = cards()
    assert [r["label"] for r in c[0]["rows"]] == ["1", "2"]
    assert [r["label"] for r in c[1]["rows"]] == ["1", "2"]
    assert [r["label"] for r in c[2]["rows"]] == ["A1", "A2"]
    assert [r["label"] for r in c[3]["rows"]] == ["B1", "B2"]


def test_identical_sets_merge_and_short_set_gets_own_chip():
    assert chips(1, 0) == [("3 × 5 @ 70 kg", "ok"), ("4 @ 70 kg", "low")]
    assert chips(1, 1) == [("3 × 8 /side @ 20 kg", "ok")]
    assert chips(2, 0) == [("3 × 8 /side @ 16 kg", "ok")]
    assert chips(2, 1) == [("2 × 12 @ 40 kg", "ok"), ("10 @ 40 kg", "low")]
    assert chips(0, 0) == [("2 × 15", "ok")]
    assert chips(0, 1) == [("2 × 8 /side", "ok")]


def test_interval_and_stretch_times():
    assert chips(3, 0) == [("3 × 40 s", "ok")]
    assert chips(4, 0) == [("2 × 30 s /side", "ok")]
    assert chips(4, 1) == [("45 s /side", "ok")]


def test_unlogged_planned_sets_are_grey():
    lg = logged()
    lg["sections"][1]["exercises"][1]["sets"] = []
    out = ss.build_sections(lg, PLAN)
    assert [(c["text"], c["status"]) for c in out[1]["rows"][1]["chips"]] == [("3 × 8 /side @ 20 kg", "planned")]


def test_no_plan_everything_done():
    out = ss.build_sections(logged(), None)
    assert all(c["status"] == "ok" for s in out for r in s["rows"] for c in r["chips"])


def test_tiles():
    t = ss.build_tiles(logged(), PLAN, duration_seconds=38 * 60, plan_minutes=40, rpe=7, tss=32.4)
    by = {x["label"]: x for x in t}
    assert list(by) == ["Time", "Volume", "Sets", "RPE", "TSS"]
    assert by["Time"]["value"] == "38 min" and by["Time"]["sub"] == "plan 40"
    assert by["Sets"]["value"] == "24 / 26"
    assert by["Sets"]["sub"] == "2 short"
    assert by["RPE"]["value"] == "7" and by["RPE"]["sub"] == "plan 7"
    assert by["TSS"]["value"] == "32" and by["TSS"]["sub"] == "from time × RPE"
    assert by["Volume"]["value"].endswith(" kg") and by["Volume"]["sub"].startswith("plan ")


def test_sets_tile_counts_planned_total():
    t = {x["label"]: x for x in ss.build_tiles(PLAN, PLAN, None, None, None, None)}
    assert t["Sets"]["value"] == "26 / 26" and t["Sets"]["sub"] == ""


def test_last_three():
    prior = [{"date": "2026-11-30", "sets": 4, "reps": 5, "kg": 67.5}, {"date": "2026-11-23", "sets": 4, "reps": 5, "kg": 65},
             {"date": "2026-11-16", "sets": 3, "reps": 5, "kg": 65}]
    out = ss.format_last_three("Back squat", prior)
    assert out["title"] == "Last 3 times · Back squat"
    assert out["line"] == "30 Nov 4×5 @ 67.5 · 23 Nov 4×5 @ 65 · 16 Nov 3×5 @ 65"


def test_anchor_lift_picked():
    assert ss.anchor_lift_name(logged()) == "Back squat"


def call(expr):
    script = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}};"
              "require(%r);console.log(JSON.stringify(%s))" % (str(ROOT / VIEW), expr))
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_view_renders_board():
    cs = cards()
    tiles = ss.build_tiles(logged(), PLAN, 38 * 60, 40, 7, 32.4)
    ll = ss.format_last_three("Back squat", [{"date": "2026-11-30", "sets": 4, "reps": 5, "kg": 67.5}])
    board = {"tiles": tiles, "sections": cs, "last3": ll}
    h = call("SessionDrawerView.body('strength', Object.assign(%s, {sectionsHtml: SessionDrawerView.strengthBoard(%s)}))"
             % (json.dumps({"tiles": tiles, "name": "Strength A · lower", "date": "2026-12-14"}), json.dumps(board)))
    assert h.index("<i>Time</i>") < h.index("<i>Volume</i>") < h.index("<i>Sets</i>") < h.index("<i>RPE</i>") < h.index("<i>TSS</i>")
    assert ">Sections<" in h and "under plan" in h
    assert h.index("WARM-UP") < h.index("STRAIGHT SETS") < h.index("SUPERSET") < h.index("INTERVAL") < h.index("COOL-DOWN")
    assert 'sd-set ok">3 × 5 @ 70 kg' in h and 'sd-set low">4 @ 70 kg' in h
    assert "Last 3 times · Back squat" in h


def test_old_breakdown_removed():
    assert "Breakdown · plan vs done" not in VIEW_SRC
    assert "function strengthSections" not in VIEW_SRC
    assert "strengthSections(" not in CTRL
