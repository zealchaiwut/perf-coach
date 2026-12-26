"""#2387 Run drawer: the answer first, details on demand.

One test per acceptance criterion. Pure rules live in backend/services/run_drawer.py
(the one owner of: interval-set rule, card visibility, verdict sentence, decoupling
tone, TSS note). The drawer JS only draws what this block says.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from backend.services import run_drawer as rd

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
DRAWER_JS = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
VIEW_JS = (ROOT / "frontend/js/lib/session-drawer-view.js").read_text()
CSS = (ROOT / "frontend/css/session-drawer.css").read_text()
FST_JS = (ROOT / "frontend/js/lib/fitness-signal-table.js").read_text()


def lap(km, sec, hr=None, w=None):
    return {"distance_km": km, "duration_seconds": sec, "avg_hr": hr, "avg_power": w}


EASY_LAPS = [lap(1.14, 545, 118, 220), lap(2.0, 902, 132, 230), lap(2.02, 900, 142, 235), lap(1.93, 900, 142, 225), lap(1.2, 608, 139, 201)]
INTERVAL_LAPS = [lap(0.33, 120, 146 + i, 284 + i) if i % 2 == 0 else lap(0.25, 120, 130, 180) for i in range(8)]


def summary(**kw):
    base = dict(run_subtype=None, laps=EASY_LAPS, plan=None, has_gps=False,
                has_power=True, tss_power=61.0, tss_stryd=45.0, decoupling_pct=None, grade_percent=None,
                zones_low_pct=95.0, signal_rows=[], form=None, source="stryd", is_race=False,
                plan_type=None, efficiency=True, has_interval_laps=False, tss=61.0)
    base.update(kw)
    return rd.run_drawer_block(**base)


# AC: Interval set only for interval type / plan / laps. Easy run with manual laps: laps only.
def test_easy_run_with_manual_laps_has_no_interval_set():
    b = summary()
    assert b["show"]["interval_set"] is False and b["show"]["laps"] is True


def test_interval_set_for_interval_subtype():
    assert summary(run_subtype="interval")["show"]["interval_set"] is True


def test_interval_set_for_interval_plan():
    assert summary(plan_type="intervals")["show"]["interval_set"] is True


def test_interval_set_for_interval_laps():
    assert summary(laps=INTERVAL_LAPS, has_interval_laps=True)["show"]["interval_set"] is True


def test_stored_easy_subtype_beats_lap_shape():
    assert summary(run_subtype="easy", laps=INTERVAL_LAPS)["show"]["interval_set"] is False


# AC: a card without data is not shown; Route only with GPS.
def test_route_only_with_gps():
    assert summary(has_gps=False)["show"]["route"] is False
    assert summary(has_gps=True)["show"]["route"] is True


def test_planned_vs_done_is_not_a_card():
    """The plan is named in the header and judged in the one sentence: no separate card."""
    assert "planned_vs_done" not in summary(plan={"planned_id": "x"})["show"]


def test_run_without_power_shows_no_power_cards():
    b = summary(has_power=False, laps=[lap(1, 360, 140), lap(1, 361, 141)], tss_power=None, tss_stryd=None,
                zones_low_pct=None, efficiency=False)
    s = b["show"]
    assert not s["power_zones"] and not s["efficiency"]
    assert all(v in (True, False) for v in s.values())
    assert b["tss_note"] is None


def test_every_empty_card_is_off_for_bare_run():
    b = summary(has_gps=False, has_power=False, laps=[], plan=None, tss_power=None, tss_stryd=None,
                zones_low_pct=None, efficiency=False, signal_rows=[], form=None, source=None)
    assert not any(b["show"].values())


# AC: two TSS values explained in one line.
def test_tss_note_when_two_values_differ():
    assert summary()["tss_note"] == "Your power method gives 61. Stryd itself reports 45."


def test_tss_note_absent_when_values_close_or_missing():
    assert summary(tss_stryd=60.0)["tss_note"] is None
    assert summary(tss_stryd=None)["tss_note"] is None


# AC: decoupling neutral on treadmill incline or intervals.
def test_decoupling_neutral_on_incline():
    d = summary(decoupling_pct=12.0, grade_percent=2.0)["decoupling"]
    assert d["neutral"] is True and "treadmill" in d["sentence"].lower() and "does not count against you" in d["sentence"]


def test_decoupling_neutral_on_intervals():
    d = summary(decoupling_pct=12.0, run_subtype="interval")["decoupling"]
    assert d["neutral"] is True


def test_decoupling_not_neutral_on_flat_easy_run():
    d = summary(decoupling_pct=12.0)["decoupling"]
    assert d["neutral"] is False and d["sentence"]


def test_decoupling_none_without_value():
    assert summary(decoupling_pct=None)["decoupling"] is None


# AC: fitness signal full names, only the moved axes, or No change.
def _rows(moved):
    names = {"endurance": "Endurance", "speed": "Speed", "economy": "Economy"}
    return [{"axis": k, "label": names[k], "status": "raised" if k in moved else "counted", "delta": 1 if k in moved else 0,
             "score": 40, "reason": "r"} for k in names]


def test_signal_lists_only_moved_axes_with_full_names():
    s = summary(signal_rows=_rows({"speed"}))["signal"]
    assert [m["label"] for m in s["moved"]] == ["Speed"] and s["text"] == "Speed +1"


def test_signal_first_score_with_zero_delta_is_no_change():
    rows = [{"axis": "endurance", "label": "Endurance", "status": "first", "delta": 0.0, "score": None, "reason": "r"}]
    assert summary(signal_rows=rows)["signal"]["text"] == "No change"


def test_signal_no_change():
    s = summary(signal_rows=_rows(set()))["signal"]
    assert s["moved"] == [] and s["text"] == "No change"


# AC: one sentence on how the run went.
def test_verdict_easy_run_uses_zone_share():
    v = summary()["verdict"]
    assert v["title"] == "A true easy run" and "95%" in v["text"]


def test_verdict_against_plan_when_planned():
    v = summary(plan={"planned_id": "x", "planned_name": "Easy 8k", "planned_tss": 55.0}, tss_power=61.0)["verdict"]
    assert v and "plan" in (v["title"] + v["text"]).lower()


def test_verdict_none_without_data():
    assert summary(zones_low_pct=None, tss_power=None, tss_stryd=None, laps=[])["verdict"] is None


def test_verdict_has_no_stryd_ids():
    assert "activity" not in json.dumps(summary()).lower()


# AC: source shows once.
def test_source_label_once():
    assert summary()["source_label"] == "Stryd"
    assert summary(source="strava+stryd")["source_label"] == "Strava and Stryd"


# ---- the /full endpoint carries the block ----
def test_full_endpoint_wires_block():
    src = (ROOT / "backend/main.py").read_text()
    assert "run_drawer_block" in src and 'response_body["run_drawer"]' in src


# ---- front end ----
def test_drawer_width_560_from_1280():
    # one width rule, no extra breakpoint (#2382 allows 640 and 1024 only)
    assert "body.rv-page .sd-drawer { width: min(560px, 100vw); }" in CSS
    assert "min-width: 1280px" not in CSS
    assert "max-width: 640px) { body.rv-page .sd-drawer { width: 100vw; } }" in CSS


def test_order_is_header_tiles_verdict_laps_details():
    assert "sd-verdict" in VIEW_JS and "sd-more-detail" in VIEW_JS
    i = [VIEW_JS.find(k) for k in ("sdTiles", "runVerdict(d.verdict)", "sd-run-sections")]
    assert all(x >= 0 for x in i) and i == sorted(i)
    run = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    a = run[run.index("if (answerFirst)"):]
    assert a.index("(shw.laps ? lapsBlock") < a.index("(shw.interval_set ? intervalsBlock") < a.index('class="sd-acc sd-more-detail"')


def test_details_closed_by_default():
    run = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    for src in (run, VIEW_JS):
        assert re.search(r'<details class="sd-acc sd-more-detail"(?![^>]*\bopen\b)', src)


def test_five_tiles_and_no_stryd_pills():
    assert 'sd-tiles5" id="sdTiles"' in VIEW_JS
    run = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    assert "Stryd · TSS" not in run
    title = VIEW_JS.split("function titleBlock")[1].split("function dayTile")[0]
    assert "chip(d.source)" not in title  # no done session gets a source chip: the source is in the date line
    assert "' · from ' + d.source" in title


def test_no_activity_ids_in_drawer():
    run = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    assert "Merged from" not in run


def test_strength_keeps_layout_and_gets_closed_details():
    assert "strengthTiles" in VIEW_JS
    assert re.search(r"function strengthBoard[\s\S]*moreDetail\(", VIEW_JS)


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_signal_render_moved_only_node():
    js = ("global.window=global;global.AppCommon={escapeHtml:s=>String(s)};"
          "eval(require('fs').readFileSync(%r,'utf8'));"
          "const rows=[{axis:'speed',label:'Speed',status:'raised',delta:1,score:50,reason:'r'},{axis:'endurance',label:'Endurance',status:'counted',delta:0,score:40,reason:'r'},{axis:'economy',label:'Economy',status:'first',delta:0,score:null,reason:'r'}];"
          "console.log(JSON.stringify([FitnessSignalTable.render({axis_signal:rows},{kind:'run',movedOnly:true}),FitnessSignalTable.render({axis_signal:[rows[1]]},{kind:'run',movedOnly:true})]))"
          % str(ROOT / "frontend/js/lib/fitness-signal-table.js"))
    a, b = json.loads(subprocess.check_output([NODE, "-e", js], text=True))
    assert "Speed" in a and "Endurance" not in a and "Economy" not in a
    assert "No change" in b


def test_lap_table_fits_the_drawer_without_sideways_scroll():
    assert ".sd .rd4-lap-table { min-width: 0; }" in CSS


def test_phone_tiles_fill_both_rows():
    assert "repeat(6, minmax(0, 1fr))" in CSS and ".sd-tiles5 .sd-tile:nth-child(n+4) { grid-column: span 3; }" in CSS


def test_details_row_lists_only_cards_that_exist():
    run = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    assert "if (shw.source_sync) detSummary.push" in run and "(det ? '<details" in run
