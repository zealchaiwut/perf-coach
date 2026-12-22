"""#2314: each session shows one kind pill and one detail pill, never the same word twice."""
import json, shutil, subprocess
from pathlib import Path
import pytest
from backend.services.session_cards import detail_pill, kind_pill

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@pytest.mark.parametrize("kind,v2,fb,kp,dp", [
    ("run", {"slot": "intervals", "variant": "hills", "ladder_step": "I1"}, "Intervals", "Run", "Intervals I1"),
    ("run", {"slot": "threshold", "variant": "tempo", "ladder_step": "T1"}, "Tempo", "Run", "Tempo T1"),
    ("run", {"slot": "long"}, "Long", "Run", "Long"),
    ("run", {"slot": "easy", "variant": "easy_strides"}, "Easy", "Run", "Easy + strides"),
    ("run", {"slot": "easy", "variant": "easy"}, "Easy", "Run", "Easy"),
    ("strength", {"slot": "strength", "variant": "A_lower"}, "Strength", "Strength", "Lower (A)"),
    ("strength", {"slot": "strength", "variant": "B_upper_core"}, "Strength", "Strength", "Upper / core (B)"),
    ("strength", {"slot": "strength", "variant": "light"}, "Strength", "Strength", "Light"),
    ("plyo", {"slot": "plyo", "variant": "P2", "ladder_step": "P2"}, "Plyo", "Plyo", "P2"),
    ("strength", {}, "Strength", "Strength", None),
    ("race", {}, "Race", "Race", None),
])
def test_pills(kind, v2, fb, kp, dp):
    assert kind_pill(kind) == kp
    d = detail_pill(v2, kind, fb)
    assert d == dp
    assert d is None or d.lower() != kp.lower()


def _node(code):
    return subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(not NODE, reason="node missing")
def test_card_renders_two_pills_no_repeat():
    code = """global.window=global;global.AppCommon={escapeHtml:s=>String(s)};
require('%s/frontend/js/lib/session-card.js');
const c=(o)=>window.SessionCard.html(Object.assign({state:'planned',name:'x',date:'2026-12-14'},o));
console.log(JSON.stringify([c({kind:'strength',typeLabel:'Strength',kindLabel:'Strength',detailLabel:'Lower (A)'}),
 c({kind:'strength',kindLabel:'Strength',detailLabel:'Strength'}), c({kind:'run',kindLabel:'Run',detailLabel:'Intervals I1',slot:'intervals',ladderStep:'I1'})]))""" % ROOT
    a, b, r = json.loads(_node(code))
    assert a.count('sc-ty') == 1 and 'Lower (A)' in a and a.count('>Strength<') == 1
    assert 'sc-detail' not in b
    assert r.count('sc-ty') == 1 and r.count('class="sc-detail"') == 1 and 'sc-slot' not in r and 'sc-step' not in r


def test_drawer_has_no_duplicate_type_chip():
    v = (ROOT / "frontend/js/lib/session-drawer-view.js").read_text()
    assert "chip(d.typeLabel || 'RUN'" not in v
    assert "detailLabel" in v
