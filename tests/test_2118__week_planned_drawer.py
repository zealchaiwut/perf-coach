"""#2118 Week planned drawer: derived read-only TSS, strength section cards, drag closes, width."""
import json, pathlib, shutil, subprocess
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
VIEW = "frontend/js/lib/session-drawer-view.js"
CTRL = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
CSS = (ROOT / "frontend/css/session-drawer.css").read_text()


def call(expr):
    script = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}};"
              "require(%r);console.log(JSON.stringify(%s))" % (str(ROOT / VIEW), expr))
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout)


BASE = dict(typeLabel="Strength", sourceLabel="Planned · Coach", name="Light strength", date="2026-12-14", dayLabel="Mon 14",
            durationMin=40, tss=38, coachNote="Easy week.", editable=True)
SEC = [dict(badge="WARM-UP", name="Warm-up", meta="8 min", rows=[dict(label="1", name="Cat-cow")]),
       dict(badge="STRAIGHT SETS", name="Main", meta="", rows=[dict(label="1", name="Goblet squat")]),
       dict(badge="COOL-DOWN", name="Cool-down", meta="5 min", rows=[dict(label="1", name="Hamstring stretch")])]


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_tss_cannot_be_typed_and_shows_unit():
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(BASE))
    assert 'data-sd-field="tss"' not in h
    assert "~38</span> TSS" in h
    assert 'data-sd-field="duration"' not in h and 'data-sd-field="day"' not in h  # #2332 read-only


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_strength_cards_show_exercise_names():
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(dict(BASE, strengthSections=SEC)))
    # #2332: a section name that only repeats its chip shows the chip alone (WARM-UP, not WARM-UP Warm-up)
    for n in ("WARM-UP", "Main", "COOL-DOWN", "Cat-cow", "Goblet squat", "Hamstring stretch"):
        assert n in h
    assert 'sd-sn">Warm-up<' not in h and 'sd-sn">Cool-down<' not in h
    assert "Coach note" in h


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_run_shows_section_headers_with_targets_no_exercises():
    d = dict(BASE, typeLabel="Intervals", sections=[dict(name=n, target="10 min easy", kind="") for n in ("Warm-up", "Reps", "Cool-down")])
    h = call("SessionDrawerView.body('planned', %s)" % json.dumps(d))
    assert h.count("sd-sech") == 3 and "10 min easy" in h


def test_footer_order_and_drag_close_and_width():
    assert "'dragstart', close" not in CTRL  # #2345: modal drawer, no drag pass-through
    assert "saveEdits" not in CTRL  # #2332: no hidden edit buffer; the editor owns Save
    assert "min(520px, 100vw)" in CSS and "sd-pass" not in CSS


def test_api_planned_strength_sections_helper():
    from backend.main import _planned_strength_sections

    class P:
        session_v2 = None
        structure = {"exercises": [{"name": "Goblet squat", "sets": 3, "reps": 8}]}
    out = _planned_strength_sections(P())
    names = [r["name"] for s in out for r in s["rows"]]
    assert "Goblet squat" in names
    assert all(r["chips"] == [] for s in out for r in s["rows"])
