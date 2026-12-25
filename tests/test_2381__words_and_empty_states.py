"""#2381 ACs: empty-state component, dash tooltip, short forms in brackets, 1 h 05 durations."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PF = (ROOT / "frontend/js/page-frame.js").read_text()
PAGES = ["plan", "log", "trends", "performance", "weekly-check-in"]
NODE = shutil.which("node")


def _run(expr):
    src = "global.window=global;global.AppCommon={escapeHtml:s=>s.split('&').join('&amp;').split('\\x22').join('&quot;')};global.document={readyState:'complete',addEventListener(){},querySelectorAll(){return[]},querySelector(){return null},body:{}};" \
          + PF + ";console.log(JSON.stringify(" + expr + "))"
    return subprocess.run([NODE, "-e", src], capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_duration_rule():
    assert _run("[RvWords.duration(45),RvWords.duration(65),RvWords.duration(120),RvWords.duration(null)]") == '["45 min","1 h 05","2 h 00",null]'


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_race_time_rule():
    assert _run("RvWords.raceTime(8416)") == '"2:20:16"'


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_short_form_only_on_first_use():
    assert _run("[RvWords.term('Fitness','CTL'),RvWords.term('Fitness','CTL')]") == '["Fitness (CTL)","Fitness"]'


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_dash_has_tooltip_and_empty_has_reason_and_one_action():
    d = _run("RvWords.dash('No fitness value yet')")
    assert 'title=\\"No fitness value yet\\"' in d and "\u2014" in d
    e = _run("RvWords.empty('No sessions match.','<button>Clear</button>')")
    assert "rv-empty__reason" in e and e.count("<button>") == 1


def test_pages_load_the_helper_before_page_scripts():
    for p in PAGES:
        h = (ROOT / f"frontend/pages/v2-{'training-' + p if p in ('plan','log','trends') else p}.html").read_text()
        assert "/js/page-frame.js" in h, p


def test_trends_uses_words_not_bare_codes():
    js = (ROOT / "frontend/js/v2-training-trends.js").read_text()
    assert 'RvWords.term("Fitness", "CTL")' in js
    assert ">CTL · fitness<" not in js 
    assert 'RvWords.dash(' in js


def test_log_no_lone_trailing_dash_and_uses_empty_component():
    js = (ROOT / "frontend/js/v2-training-log.js").read_text()
    assert "needs RPE</span>' : '—'" not in js
    assert "RvWords.empty(" in js


def test_checkin_hours_use_duration_rule_and_dash_tooltip():
    js = (ROOT / "frontend/js/v2-weekly-check-in.js").read_text()
    assert 'hours + " h"' not in js
    assert "RvWords.duration(" in js and "RvWords.dash(" in js


def test_empty_state_css_exists_once():
    css = (ROOT / "frontend/css/revamp.css").read_text()
    assert len(re.findall(r"\.rv-empty\s*\{", css)) == 1
    assert ".rv-dash" in css


def test_phone_css_under_30kb():
    import gzip  # noqa: F401
    css = (ROOT / "frontend/css/m-v3.css").read_text()
    mini = re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    assert len(mini.encode()) < 30 * 1024


def test_hours_use_duration_rule_in_trends_and_season():
    t = (ROOT / "frontend/js/v2-training-trends.js").read_text()
    s = (ROOT / "frontend/js/v3-season.js").read_text()
    assert '" h</span>' not in t and "RvWords.duration(" in t
    assert '+ " h")' not in s and "RvWords.duration(" in s
