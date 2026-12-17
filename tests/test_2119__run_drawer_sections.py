"""#2119 run drawer: sections always present, cleaner header, TSS label, effort chart."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.services import plan_vs_done as pvd

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
VIEW = (ROOT / "frontend/js/lib/session-drawer-view.js").read_text()
RUN = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()


def _call(expr):
    js = "global.window=global;global.AppCommon={escapeHtml:s=>String(s)};" \
         "eval(require('fs').readFileSync(%r,'utf8'));console.log(JSON.stringify(%s))" % (str(ROOT / "frontend/js/lib/session-drawer-view.js"), expr)
    return json.loads(subprocess.check_output([NODE, "-e", js], text=True))


def test_plan_without_section_json_gets_title_sections():
    p = SimpleNamespace(session_v2=None, structure=None, name="Intervals 6 × 800 m", notes=None)
    out = pvd.run_drawer_sections(p, None)
    assert len(out) == 3
    assert [c["name"] for c in out][0] == "Warm-up" and out[-1]["name"] == "Cool-down"
    assert "6 × 800 m" in out[1]["name"]


def test_plan_with_sections_unchanged():
    p = SimpleNamespace(session_v2={"sections": [{"type": "warmup", "name": "Warm-up", "params": {"minutes": 10}}]},
                        structure=None, name="x", notes=None)
    assert len(pvd.run_drawer_sections(p, None)) == 1


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_run_header_shows_source_chip_only():
    h = _call("SessionDrawerView.titleBlock({typeLabel:'RUN',subLabel:'INTERVAL',source:'Strava',name:'Afternoon Run',date:'2026-12-10'},'run')")
    assert "Strava" in h and ">RUN<" not in h and "INTERVAL" not in h


def test_tss_label_has_no_stray_dot():
    assert "tssSub(active.sublabel)" in RUN
    assert 'active.sublabel || "computed")' not in RUN


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_tss_sub_strips_trailing_dot():
    js = "global.window=global;" + "const s=require('fs').readFileSync(%r,'utf8');" % str(ROOT / "frontend/js/lib/run-detail-view.js") + \
         "const m=/function tssSub\\(v\\) \\{[\\s\\S]*?\\n  \\}/.exec(s)[0];eval(m+';console.log(tssSub(\"pace ·\"), tssSub(null))')"
    assert subprocess.check_output([NODE, "-e", js], text=True).split() == ["pace", "computed"]


def test_effort_bars_vary_without_power():
    assert "paceRange" in RUN
