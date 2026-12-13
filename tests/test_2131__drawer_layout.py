"""#2131 session drawer layout: chip text, row markup, tile markup, pills. Node + pure python, no HTTP."""
import json
import pathlib
import shutil
import subprocess

import pytest

from backend.services import strength_sections as ss

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


# Chip text: times over 90 s as minutes; per side; load; grouped -------------------
def test_time_over_90s_is_minutes():
    assert ss._set_text({"time_s": 240}) == "4 min"
    assert ss._set_text({"time_s": 150}) == "2.5 min"
    assert ss._set_text({"time_s": 90}) == "90 s"
    assert ss._set_text({"time_s": 40}) == "40 s"


def test_per_side_load_and_grouping():
    assert ss._set_text({"reps": 10, "side": "each"}) == "10 /side"
    assert ss._set_text({"reps": 8, "kg": 40}) == "8 @ 40 kg"
    chips = ss._row_chips([{"reps": 8, "kg": 40}] * 3, None)
    assert chips == [{"text": "3 × 8 @ 40 kg", "status": "ok"}]
    assert ss._row_chips([{"time_s": 240}], None)[0]["text"] == "4 min"


def _run(js):
    pre = ("global.window=global;global.AppCommon={escapeHtml:function(s){return String(s)}};"
           "require('./frontend/js/lib/session-drawer-view.js');const V=global.SessionDrawerView;")
    return subprocess.run([NODE, "-e", pre + js], capture_output=True, text=True, cwd=ROOT, check=True).stdout


BOARD = {"state": "done", "tiles": [{"label": "Time", "value": "29 min", "sub": "plan 25"},
                                    {"label": "Volume", "value": "3,410 kg", "sub": "plan 3,500"},
                                    {"label": "Sets", "value": "27 / 28", "sub": "1 short"},
                                    {"label": "RPE", "value": "7", "sub": "plan 7"},
                                    {"label": "TSS", "value": "32", "sub": "time × RPE"}],
         "sections": [{"badge": "STRAIGHT SETS", "name": "Heavy", "meta": "rest 2:00",
                       "rows": [{"label": "1", "name": "Back squat", "chips": [{"text": "3 × 5 @ 70 kg", "status": "ok"}]}]}]}


@pytest.mark.skipif(not NODE, reason="node missing")
def test_row_has_chips_as_third_cell_not_under_name():
    h = _run("console.log(V.strengthBoard(%s,''))" % json.dumps(BOARD))
    i = h.index('class="sd-ex')
    row = h[i:h.index("</div>", i)]
    name_end = row.index("Back squat</span>")
    assert row.index('class="sd-sets"') > name_end          # sibling cell after the name, not nested inside it
    assert '<span class="sd-en">Back squat</span>' in row


@pytest.mark.skipif(not NODE, reason="node missing")
def test_tile_value_and_unit_on_one_line():
    h = _run("console.log(V.strengthTiles(%s))" % json.dumps(BOARD["tiles"]))
    assert '<b><span class="sd-num">29</span><span class="sd-unit">min</span></b>' in h
    assert '<b><span class="sd-num">3,410</span><span class="sd-unit">kg</span></b>' in h
    assert "<b>27 / 28</b>" in h and "plan 25" in h


@pytest.mark.skipif(not NODE, reason="node missing")
def test_pills_host_present_for_strength():
    h = _run("console.log(V.body('strength',{typeLabel:'Plyo',name:'x',date:'2026-12-10',tiles:[],sectionsHtml:''}))")
    assert 'id="sd-pills"' in h


def test_strength_type_pill_wired():
    src = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
    assert "sd-typepill" in src and "'Plyo'" in src and "'Mobility'" in src
