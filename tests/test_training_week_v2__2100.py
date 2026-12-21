"""#2100 Training > Week v2 — header card, toolbar, board, next week.
Mock: docs/revamp/mocks/v3/TrainingWeekV2.dc.html. Behavioural checks run the real board JS in node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/pages/v2-training-plan.html").read_text(encoding="utf-8")
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text(encoding="utf-8")
PLAN = (ROOT / "frontend/js/v2-training-plan.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/css/v3.css").read_text(encoding="utf-8")


# --- Scope: header card -------------------------------------------------
def test_header_card_four_numbers_labels():
    for label in ("Done", "Still ahead", "Race", "Week target", "from Season ›"):
        assert label in BOARD


def test_header_bar_and_legend():
    assert "season plan " in BOARD
    assert "wk-bar" in BOARD and "wk-tick" in BOARD
    # #2255: hours come from the payload
    checks = (ROOT / "backend/services/week_checks.py").read_text()  # #2279: check line text owned by week_checks
    assert "Hard days {hd.get('hours_apart', 48)} h apart" in checks and "data.checks" in BOARD
    assert "Long run share" in checks


# --- Scope: toolbar -----------------------------------------------------
def test_toolbar_consolidated():
    for s in ("Show skipped", "Draft the week", "More ▾",
              "Import coach week", "Export"):
        assert s in BOARD
    for gone in ("+ Add session", "Suggest sessions", "v2-suggest-open", ">Redraft<", "bindSuggestFill", "+ New session"):
        assert gone not in BOARD


# --- Scope: board, next week; old markup deleted ------------------------
def test_board_today_past_and_legend():
    assert "wk-day--today" in BOARD and "wk-day--past" in BOARD
    assert "Draft · not counted until kept" in BOARD
    assert "Race (fixed, from Season)" in BOARD
    assert "Click any card to open it. Drag a planned or draft card to another day." in BOARD


def test_next_week_read_only_with_open_week():
    assert "Open week ›" in BOARD
    assert "Nothing counts until you open the week and keep it." in BOARD
    assert "wk-mc--dr" in BOARD


def test_old_target_card_rules_row_removed():
    assert 'id="v2-plan-week-load"' not in HTML
    for gone in ("rv-plan-load-bar", "ruleChipsHtml", "function statusBadge", "v3-week-rules"):
        assert gone not in PLAN
    assert "rv-week-board-card" not in BOARD and "v3-mini" not in BOARD


def test_no_text_under_11px_in_new_css():
    import re
    block = CSS.split("/* #2100", 1)[1]
    sizes = [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)px", block)]
    assert sizes and min(sizes) >= 11


# --- Acceptance: Thu 10 Dec numbers ------------------------------------
NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_thu_10_dec_header_reads_107_40_121_196():
    script = r"""
const fs=require('fs');
global.window=global;
global.document={getElementById:()=>null,querySelectorAll:()=>[],createElement:()=>({})};
global.AppCommon={escapeHtml:s=>String(s),addDaysISO:(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10)},todayISO:()=>'2026-12-10'};
global.SessionCard={html:()=>'',ghostHtml:()=>'',emptyDayHtml:()=>''};
eval(fs.readFileSync(process.argv[1],'utf8'));
const h=window.V2PlanWeekBoard._test.headerHtml({week_start:'2026-12-07',week_end:'2026-12-13',
 days:[{date:'2026-12-13',label:'Sun',items:[{kind:'race',name:'Adda Half Marathon',estimated_tss:121,planned_date:'2026-12-13'}]}],
 drafts:[{estimated_tss:40}],skipped_count:0},
 {week_start:'2026-12-07',logged_tss:107,planned_tss:0,target_tss:196,race_tss:121,phase:'build_1'},'2026-12-10');
console.log(JSON.stringify(h));
"""
    out = subprocess.run([NODE, "-e", script, str(ROOT / "frontend/js/v2-plan-week-board.js")],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    html = json.loads(out.stdout)
    import re
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    assert "Done 107 TSS" in text
    assert "Still ahead 40 draft" in text
    assert "Race 121 Sun · Adda" in text
    assert "Week target 196" in text
    assert "done 107" in text and "draft 40" in text and "season plan 196 + race 121" in text
    assert "width:33.8%" in html and "width:12.6%" in html
    assert "Last week" not in text


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_header_shows_last_week_tss_and_distance():
    script = r"""
const fs=require('fs');
global.window=global;
global.document={getElementById:()=>null,querySelectorAll:()=>[],createElement:()=>({})};
global.AppCommon={escapeHtml:s=>String(s),addDaysISO:(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10)},todayISO:()=>'2026-12-18'};
global.SessionCard={html:()=>'',ghostHtml:()=>'',emptyDayHtml:()=>''};
eval(fs.readFileSync(process.argv[1],'utf8'));
const h=window.V2PlanWeekBoard._test.headerHtml({week_start:'2026-12-14',week_end:'2026-12-20',days:[],drafts:[],skipped_count:0},
 {logged_tss:115,planned_tss:0,target_tss:111,race_tss:161,phase:'mini_taper',prev_week:{tss:293,km:39.6}},'2026-12-18');
console.log(JSON.stringify(h));
"""
    out = subprocess.run([NODE, "-e", script, str(ROOT / "frontend/js/v2-plan-week-board.js")],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    html = json.loads(out.stdout)
    import re
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    assert "Done 115 TSS" in text and "Week target 111" in text
    assert "115 / 293 TSS" in text and "0 / 39.6 km" in text
    assert "wk-nums" in html and html.index("wk-nums") < html.index("wk-cmp") < html.index("wk-prog")


def test_prev_week_compare_reads_week_view_totals():
    from backend.services.revamp_week import prev_week_compare
    assert prev_week_compare({"tss_total": 293.4, "distance_km": 39.64}) == {"tss": 293, "km": 39.6}
    assert prev_week_compare({}) == {"tss": 0, "km": 0.0}
