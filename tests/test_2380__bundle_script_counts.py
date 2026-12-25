"""#2380: Week, Season and Log load at most 8 script files; bundles carry every module in order; strip has a retry state."""
import re
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from backend import main as m

ROOT = Path(__file__).resolve().parent.parent
PAGES = {"week": "v2-training-plan.html", "log": "v2-training-log.html", "season": "v2-performance.html"}


def _build():
    subprocess.run([sys.executable, str(ROOT / "scripts/build_page_bundles.py")], check=True, cwd=ROOT)


def _srcs(name):
    html = (ROOT / "frontend/pages" / PAGES[name]).read_text()
    blk = re.search(rf"{name}-bundle:js:start -->(.*?)<!-- {name}-bundle:js:end", html, re.S).group(1)
    return re.findall(r'<script src="(/js/[^"?]+)', blk)


def test_bundles_contain_every_module_in_order():  # AC: keep load order
    _build()
    for name in PAGES:
        js = (ROOT / f"frontend/js/{name}-bundle.js").read_text()
        pos = -1
        srcs = _srcs(name)
        assert len(srcs) > 5
        for s in srcs:
            i = js.index(f"/* --- {s} ---")
            assert i > pos, (name, s)
            pos = i
            assert (ROOT / "frontend" / s.lstrip("/")).read_text().strip() in js


def test_served_pages_load_at_most_8_scripts_with_hashed_bundle():  # AC: <= 8 files, content-hash versions
    _build()
    c = TestClient(m.app)
    for name, f in PAGES.items():
        html = m._render_bundled_page(f, name).body.decode()
        tags = re.findall(r"<script[^>]+src=", html)
        assert len(tags) <= 8, (name, len(tags))
        assert re.search(rf'/js/{name}-bundle\.js\?v=[0-9a-f]{{12}}', html)
        assert f"{name}-bundle:js" not in html
        for s in _srcs(name):
            assert s not in html


def test_strip_has_placeholder_and_retry():  # AC: failed card shows message + Try again in same space
    js = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
    assert "Try again" in js and "v3-strip-retry" in js
    css = (ROOT / "frontend/css/v3.css").read_text()
    assert "#v3-week-strip { min-height: 176px; }" in css
    assert ".wk-strip-card--note { min-height: 176px;" in css
