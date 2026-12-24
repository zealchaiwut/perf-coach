"""#2370 — race preview: node unit tests + a real-browser check (no live HTTP, no DB)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "frontend/js/v3-season.js"


def test_node_unit_tests():
    if not shutil.which("node"):
        pytest.skip("node missing")
    r = subprocess.run(["node", str(ROOT / "tests/frontend/race-preview.test.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_css_and_label_static():
    js = JS.read_text()
    assert "Planned effort · RPE <span" not in js  # label no longer runs into the TSS estimate
    assert "Add a date to see what changes." in js
    css = (ROOT / "frontend/css/v3.css").read_text()
    assert "v3-modal-cols { display: flex; flex-wrap: wrap; flex: 1; min-height: 0; overflow-y: auto; }" in css


def test_dialog_text_has_no_nan_in_browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            pytest.skip("chromium not installed")
        pg = b.new_page()
        pg.set_content("<html><body class='rv-page'><div id='v3-drawer-host'></div></body></html>")
        pg.add_script_tag(content=JS.read_text())
        wk = lambda s, e, t, l: {"week_start": s, "week_end": e, "training_tss": t, "phase_label": l}
        before = [wk("2026-11-30", "2026-12-06", 300, "Build"), wk("2027-01-04", "2027-01-10", 320, "Build")]
        states = [
            ({"race_date": "", "distance_km": 21.1}, before),
            ({"race_date": "2027-03-01", "distance_km": 21.1}, before),
            ({"race_date": "2027-03-01", "distance_km": 21.1},
             [wk("2026-11-30", "2026-12-06", 10, "Build"), wk("2027-01-04", "2027-01-10", 400, "Taper")]),
            ({"race_date": "2027-03-01", "distance_km": 21.1}, [{"week_start": "2027-01-04"}]),
        ]
        for draft, after in states:
            text = pg.evaluate(
                """([d, before, after]) => { const h = V3Season._test.racePreviewHtml(d, {weeks: after}, before, '2026-12-24');
                   const el = document.createElement('div'); el.innerHTML = h; document.body.appendChild(el); return el.textContent; }""",
                [draft, before, after],
            )
            for bad in ("NaN", "undefined", "null"):
                assert bad not in text, (bad, text)
        b.close()
