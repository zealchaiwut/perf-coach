"""Issue #2304 — Clear this week (bindPainNotice) must not throw ReferenceError on csrfFetch."""
import json
import shutil
import subprocess
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOARD = ROOT / "frontend/js/v2-plan-week-board.js"
NODE = shutil.which("node")

SCRIPT = r"""
const fs=require('fs');
global.window=global;
const calls=[];
let clickHandler=null;
const btn={disabled:false,set onclick(f){clickHandler=f}};
const noticeEl={remove(){calls.push('removed')}};
global.document={getElementById:()=>null,querySelectorAll:()=>[],createElement:()=>({})};
global.AppCommon={escapeHtml:s=>String(s),
  fetchWithCsrf:(u,o)=>{calls.push([u,o.method]);return Promise.resolve({ok:true})}};
global.RevampUI={showToast:m=>calls.push('toast:'+m)};
eval(fs.readFileSync(process.argv[1],'utf8'));
const root={querySelector:s=>s==='[data-pain-clear]'?btn:noticeEl};
const data={pain_notice:{active:true}};
window.V2PlanWeekBoard._test.bindPainNotice(root,data);
clickHandler();
setTimeout(()=>{console.log(JSON.stringify({calls,notice:data.pain_notice}))},20);
"""


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_clear_this_week_sends_request_without_reference_error():
    out = subprocess.run([NODE, "-e", SCRIPT, str(BOARD)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout)
    assert ["/api/plan/pain-notice/clear", "POST"] in res["calls"]
    assert "toast:Notice cleared" in res["calls"]
    assert res["notice"]["active"] is False
