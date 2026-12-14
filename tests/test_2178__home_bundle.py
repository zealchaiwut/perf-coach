"""#2178 M-5: Home bundle + immutable caching for versioned static files. In-process only."""
import re
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from backend import main as m

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "frontend/pages/v2-home.html"


def _source_urls(kind):
    html = PAGE.read_text()
    blk = re.search(rf"home-bundle:{kind}:start -->(.*?)<!-- home-bundle:{kind}:end", html, re.S).group(1)
    pat = r'<script src="(/js/[^"?]+)' if kind == "js" else r'href="(/css/[^"?]+)'
    return re.findall(pat, blk)


def _build():
    subprocess.run([sys.executable, str(ROOT / "scripts/build_home_bundle.py")], check=True, cwd=ROOT)


def test_bundle_contains_every_module_in_order():  # AC: bundle has every module
    _build()
    js = (ROOT / "frontend/js/home-bundle.js").read_text()
    srcs = _source_urls("js")
    assert len(srcs) >= 20
    pos = -1
    for s in srcs:
        i = js.index(f"/* --- {s} ---")
        assert i > pos, s
        pos = i
        assert (ROOT / "frontend" / s.lstrip("/")).read_text().strip() in js
    assert (ROOT / "frontend/js/home-bundle.js.map").is_file()
    css = (ROOT / "frontend/css/home-bundle.css").read_text()
    for s in _source_urls("css"):
        assert (ROOT / "frontend" / s.lstrip("/")).read_text().strip() in css


def test_home_page_references_bundle_with_hash():  # AC: Home page references the bundle
    _build()
    html = m._render_home_page().body.decode()
    assert re.search(r'/js/home-bundle\.js\?v=[0-9a-f]{12}"', html)
    assert re.search(r'/css/home-bundle\.css\?v=[0-9a-f]{12}"', html)
    assert "/js/home-v4-days.js" not in html
    assert len(re.findall(r"<script src", html)) + len(re.findall(r'rel="stylesheet"', html)) <= 6


def test_home_falls_back_to_separate_files_when_bundle_missing(tmp_path, monkeypatch):  # AC: dev fallback
    root = tmp_path
    (root / "frontend/pages").mkdir(parents=True)
    (root / "frontend/pages/v2-home.html").write_text(PAGE.read_text())
    monkeypatch.setattr(m, "_static_root", root)
    html = m._render_home_page().body.decode()
    assert "/js/home-v4-days.js" in html and "home-bundle.js" not in html


def test_versioned_static_is_immutable_unversioned_is_not():  # AC: headers
    c = TestClient(m.app)
    v = c.get("/js/home-v4.js?v=abc")
    assert v.status_code == 200
    assert v.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert c.get("/css/home-v4.css?v=abc").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert c.get("/js/home-v4.js").headers["cache-control"] == "no-cache"
    assert c.get("/css/home-v4.css").headers["cache-control"] == "no-cache"
    assert c.get("/js/does-not-exist.js?v=1").headers["cache-control"] == "no-cache"


def test_other_page_still_uses_single_files():  # AC: existing pages unaffected
    html = (ROOT / "frontend/pages/v2-training-log.html").read_text()
    assert "home-bundle" not in html and "<script src=" in html
