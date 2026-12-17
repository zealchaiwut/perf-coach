"""#2106 Strength editor: JSON first, section cards beside it, live sync.
Board: docs/revamp/mocks/v3/StrengthEditor.dc.html. In-process only (node vm + schema module)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.services import session_schema as ss

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/js/v2-session-editor.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/css/session-editor.css").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/main.py").read_text(encoding="utf-8")
NODE = shutil.which("node")


def sec(t, name, exs, **params):
    return {"type": t, "name": name, "params": params, "exercises": exs}


MOCK = {"schema_version": 2, "kind": "strength", "sections": [
    sec("warmup", "Warm-up", [{"name": "Arm circles + band pull-apart", "sets": [{"reps": 15}] * 2}, {"name": "90/90 hip switch", "sets": [{"reps": 8, "side": "each"}] * 2}], minutes=6),
    sec("straight", "Heavy", [{"name": "Back squat", "sets": [{"reps": 5, "kg": 70}] * 4}, {"name": "Single-leg RDL", "sets": [{"reps": 8, "kg": 20, "side": "each"}] * 3}], rest_s=120),
    sec("superset", "Superset A", [{"name": "Bulgarian split squat", "sets": [{"reps": 8, "kg": 16, "side": "each"}]}, {"name": "Heavy calf raise", "sets": [{"reps": 12, "kg": 40}]}], rounds=3, rest_s=90),
    sec("interval", "40/20", [{"name": "Pogo hops"}, {"name": "Lateral bounds"}], rounds=6, work_s=40, rest_s=20),
    sec("cooldown", "Cool-down", [{"name": "Calf stretch", "sets": [{"time_s": 30, "side": "each"}] * 2}, {"name": "Couch stretch", "sets": [{"time_s": 45, "side": "each"}]}], minutes=5),
]}


def run_js(body, payload=None):
    script = r"""
const fs = require('fs'); const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8') || 'null');
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const sb = { console, AppCommon: { escapeHtml: esc }, document: { addEventListener(){}, removeEventListener(){}, getElementById(){ return null; } } };
sb.window = sb; vm.createContext(sb);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), sb);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), sb);
const C = sb.V2SessionEditor._core;
""" + body
    p = subprocess.run(
        [NODE, "-e", script, str(ROOT / "frontend/js/v2-session-editor.js"), str(ROOT / "frontend/js/lib/session-drawer-view.js")],
        input=json.dumps(payload), capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stderr + p.stdout
    return p.stdout


needs_node = pytest.mark.skipif(not NODE, reason="node not installed")


@needs_node
def test_paste_mock_json_gives_five_cards():
    out = run_js(r"""
const st = { text: '', lastValid: null };
C.applyText(st, C.format(input));
const html = C.renderBlocks(st);
const n = (html.match(/class="se-card/g) || []).length;
if (n !== 5) throw new Error('cards ' + n);
for (const w of ['WARM-UP','STRAIGHT SETS','SUPERSET','INTERVAL','COOL-DOWN','>A1<','>A2<','>B1<','>B2<','3 rounds','6 rounds','rest 2:00','6 min']) if (html.indexOf(w) < 0) throw new Error('missing ' + w);
console.log('ok');
""", MOCK)
    assert "ok" in out


@needs_node
def test_cards_show_names_only_no_sets_or_loads():
    out = run_js(r"""
const st = { text: '', lastValid: null }; C.applyText(st, C.format(input));
const html = C.renderBlocks(st);
if (/70 kg|5 × 70|sd-set/.test(html)) throw new Error('sets/loads leaked');
if (html.indexOf('Back squat') < 0) throw new Error('name');
console.log('ok');
""", MOCK)
    assert "ok" in out


@needs_node
def test_changing_superset_rounds_updates_card():
    changed = json.loads(json.dumps(MOCK))
    changed["sections"][2]["params"]["rounds"] = 4
    out = run_js(r"""
const st = { text: '', lastValid: null };
C.applyText(st, C.format(input[0]));
if (C.renderBlocks(st).indexOf('3 rounds') < 0) throw new Error('before');
C.applyText(st, C.format(input[1]));
const h = C.renderBlocks(st);
if (h.indexOf('4 rounds') < 0 || h.indexOf('3 rounds') >= 0) throw new Error('after');
console.log('ok');
""", [MOCK, changed])
    assert "ok" in out


@needs_node
def test_broken_json_keeps_last_cards_turns_card_red_and_blocks_save():
    text = json.dumps(MOCK, indent=2).replace('"rounds": 3', '"rounds": 3,,')
    out = run_js(r"""
const st = { text: '', lastValid: null };
C.applyText(st, C.format(input.good));
if (!C.canSave(st)) throw new Error('good should save');
C.applyText(st, input.bad);
if (C.canSave(st)) throw new Error('bad must block save');
const h = C.renderBlocks(st);
if ((h.match(/class="se-card/g) || []).length !== 5) throw new Error('last valid cards kept');
const cards = h.split('class="se-card').slice(1);
const red = cards.map((c, i) => /is-err/.test(c.split('data-si')[0]) ? i : -1).filter(i => i >= 0);
if (red.join() !== '2') throw new Error('red cards ' + red);
if (!/Line \d+/.test(h)) throw new Error('line number');
console.log('ok');
""", {"good": MOCK, "bad": text})
    assert "ok" in out


@needs_node
def test_schema_error_turns_card_red_with_line():
    bad = json.loads(json.dumps(MOCK))
    bad["sections"][2]["params"]["rounds"] = 0
    res = ss.validate_and_derive(bad)
    assert not res["ok"]
    out = run_js(r"""
const st = { text: '', lastValid: null };
C.applyText(st, C.format(input.s));
C.setSchemaErrors(st, input.errors);
if (C.canSave(st)) throw new Error('schema error must block save');
const h = C.renderBlocks(st);
if (!/is-err[^>]*data-si="2"/.test(h)) throw new Error('superset card not red');
if (!/Line \d+ · must be a whole number/.test(h)) throw new Error('detail');
console.log('ok');
""", {"s": bad, "errors": res["errors"]})
    assert "ok" in out


@needs_node
def test_section_line_ranges_for_click_to_jump():
    out = run_js(r"""
const r = C.sectionLines(C.format(input));
if (r.length !== 5) throw new Error('ranges ' + r.length);
const L = C.format(input).split('\n');
if (L[r[2].start - 1].trim() !== '{' || L[r[2].end - 1].trim() !== '},' ) throw new Error(JSON.stringify(r[2]));
if (L[r[2].start].indexOf('"superset"') < 0) throw new Error('not the superset');
if (r[3].start !== r[2].end + 1) throw new Error('adjacent');
console.log('ok');
""", MOCK)
    assert "ok" in out


def test_snippets_validate_and_cover_the_seven_kinds():
    keys = re.findall(r"\{ key: '(\w+)', label", JS)
    assert keys == ["warmup", "straight", "superset", "interval", "emom", "circuit", "cooldown"]
    out = run_js(r"console.log(JSON.stringify(C.snippets.map(s => s.sec)));") if NODE else None
    if out:
        secs = json.loads(out)
        assert ss.validate_session({"sections": secs}) == []


@needs_node
def test_logged_done_fields_read_only_in_cards():
    logged = json.loads(json.dumps(MOCK))
    logged["sections"][1]["exercises"][0]["sets"][0].update(done_reps=5, done_kg=72.5)
    out = run_js(r"""
const st = { text: '', lastValid: null }; C.applyText(st, C.format(input));
const h = C.renderBlocks(st);
if (h.indexOf('5 × 72.5 kg') < 0 && h.indexOf('5 × 72.5') < 0) throw new Error('done chip: ' + h);
console.log('ok');
""", logged)
    assert "ok" in out


def test_structure_follows_the_board():
    for needle in ("Sections · click to jump to the JSON", "+ Section ▾", "+ Exercise", "⋯ More",
                   "Save as template", "Duplicate", "Delete", "JSON schema", "Format",
                   "Cancel", "Save", "Valid · saves to the phone too", "Preview as the phone runs it ›"):
        assert needle in JS, needle
    assert JS.index('data-tab="json"') < JS.index('data-tab="form"')
    assert "tab: 'json'" in JS  # JSON is the default
    assert "minmax(0, 3fr) minmax(0, 2fr)" in CSS  # 60 : 40
    assert "se-dot" in JS  # check warning dot on the day chip
    assert "doFormat(); // Format also runs on save" in JS


def test_old_markup_and_renderers_removed():
    for gone in ("v3-se-", "data-int-work", "function renderLibrary", "function liveTss", "data-add-kind"):
        assert gone not in JS, gone


def test_both_entry_points_and_no_small_text():
    assert "openPlanned" in JS and "openLogged" in JS
    drawer = (ROOT / "frontend/js/v2-session-drawer.js").read_text(encoding="utf-8")
    assert "V2SessionEditor.openLogged" in drawer
    assert not [m for m in re.findall(r"font-size:\s*([\d.]+)px", CSS) if float(m) < 11]
    for page in ("v2-training-plan.html", "v2-training-log.html"):
        assert "session-editor.css" in (ROOT / "frontend/pages" / page).read_text(encoding="utf-8")


def test_backend_saves_one_json_for_planned_and_logged():
    assert MAIN.count("session_v2: Optional[dict] = None") == 3  # create, patch, workout patch
    assert "_checked_session_v2" in MAIN
    # the planned structure mirrors session_v2 so Week, Log and the phone read the same sections
    assert "row.structure = v2" in MAIN


def test_saved_json_round_trips_through_section_board():
    from backend.services import strength_sections as sts
    changed = json.loads(json.dumps(MOCK))
    changed["sections"][2]["params"]["rounds"] = 4
    assert ss.validate_and_derive(changed)["ok"]
    cards = sts.build_sections(changed, None)
    assert len(cards) == 5 and cards[2]["meta"] == "4 rounds"
