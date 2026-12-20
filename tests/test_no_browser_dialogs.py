"""#2114 No window.confirm/alert/prompt in the Training screens; drag warnings live in the drop preview."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend/js"
FILES = sorted(JS.glob("v2-*.js")) + [JS / "sessions.js", JS / "strength-view.js"]
DIALOG = re.compile(r"(?<![\w.])(?:(?:window|global)\.)?(confirm|alert|prompt)\s*\(")


def _code(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r"(?<![:'\"])//.*", "", l) for l in text.splitlines())


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_browser_dialogs(path):
    hits = [m.group(0) for m in DIALOG.finditer(_code(path.read_text(encoding="utf-8")))]
    assert not hits, f"{path.name} uses browser dialogs: {hits}"


def test_board_move_has_no_confirm_and_toast_carries_reason():
    b = (JS / "v2-plan-week-board.js").read_text(encoding="utf-8")
    assert "window.confirm" not in b
    assert "doPatch(true, errMsg(" in b and "' — ' + reason" in b
    assert "'Moved ' + name + ' to '" in b and "'Undo'" in b


def test_drop_preview_warning_rules_present():
    d = (JS / "v2-plan-week-drag.js").read_text(encoding="utf-8")
    for s in ("preferred rest day", "over target by ", "hard days closer than ' + hardHrs", "wk-drop-w"):
        assert s in d


def test_inline_confirm_loaded_on_pages():
    for pg in ("v2-training-plan", "v2-training-log", "v2-training-admin", "v2-performance", "sessions", "strength-view"):
        assert "inline-confirm.js" in (ROOT / f"frontend/pages/{pg}.html").read_text(encoding="utf-8")


def test_delete_row_copy():
    s = (JS / "v2-strength-drawer.js").read_text(encoding="utf-8")
    assert "Delete this session?" in s and "no: 'Keep'" in s and "yes: 'Delete'" in s


@pytest.mark.skipif(not shutil.which("node"), reason="node missing")
def test_drop_warnings_behaviour():
    script = r"""
global.window = global; global.document = {};
require(process.argv[1]);
const D = window.V2PlanWeekDrag;
const mk = (date, o) => Object.assign({date, items: []}, o||{});
const data = {days: [mk('2026-12-10'), mk('2026-12-11', {is_preferred_rest: true}), mk('2026-12-12', {items:[{id:'a', status:'planned', estimated_tss:40, name:'Easy 45 min', run_subtype:'easy'}]})], drafts: []};
const w = D.dropWarnings(data, 'a', '2026-12-11', {target_tss:110, planned_tss:50});
console.log(JSON.stringify(w));
const nextwk = {days:[mk('2026-12-15',{items:[{id:'b',status:'planned',estimated_tss:60,planned_date:'2026-12-15',run_subtype:'tempo'}]}), mk('2026-12-17'), mk('2026-12-16',{items:[{id:'c',status:'planned',estimated_tss:50,run_subtype:'interval'}]})]};
console.log(JSON.stringify(D.dropWarnings(nextwk, 'b', '2026-12-17', {target_tss:110, planned_tss:265})));
"""
    out = subprocess.run(["node", "-e", script, str(JS / "v2-plan-week-drag.js")], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    l = out.stdout.strip().splitlines()
    assert l[0] == '["preferred rest day"]'
    assert "hard days closer than 48 h" in l[1]
