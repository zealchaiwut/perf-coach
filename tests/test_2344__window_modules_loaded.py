"""#2344: a page that uses a window.* module must load the script that defines it (the #2332 merge dropped
v3-guided-draft.js and Draft the week silently fell back to quick draft). Static, no server."""
import re
from pathlib import Path

import pytest

FE = Path(__file__).resolve().parent.parent / "frontend"
PAGES = ["v2-training-plan.html", "v2-season-road.html", "v2-training-log.html", "v2-home.html"]
SRC = re.compile(r'<script[^>]+src="(/js/[^"?]+)')
DEFINE = re.compile(r"\bwindow\.([A-Z][A-Za-z0-9]+)\s*=(?!=)")
USE = re.compile(r"\bwindow\.([A-Z][A-Za-z0-9]+)\b")


def _defs(text):
    return set(DEFINE.findall(text))


def _all_defined():
    out = {}
    for f in (FE / "js").rglob("*.js"):
        for n in _defs(f.read_text(errors="ignore")):
            out.setdefault(n, set()).add(f.relative_to(FE).as_posix())
    return out


# Optional modules a page may probe for on purpose (feature-detected, with a working fallback and no console error).
OPTIONAL = {"RefineAI"}


@pytest.mark.parametrize("page", PAGES)
def test_every_window_module_used_is_loaded(page):
    html = (FE / "pages" / page).read_text()
    scripts = SRC.findall(html)
    loaded_defs, used = set(), {}
    for s in scripts:
        f = FE / s.lstrip("/")
        assert f.is_file(), f"{page} loads {s} which does not exist"
        t = f.read_text(errors="ignore")
        loaded_defs |= _defs(t)
        for n in USE.findall(t):
            used.setdefault(n, s)
    inline = "\n".join(re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", html, re.S))
    loaded_defs |= _defs(inline)
    for n in USE.findall(inline):
        used.setdefault(n, "inline")
    catalogue = _all_defined()
    missing = {n: (by, sorted(catalogue[n])) for n, by in used.items()
               if n in catalogue and n not in loaded_defs and n not in OPTIONAL}
    assert not missing, f"{page} uses window modules whose script it does not load: {missing}"


def test_guided_draft_loaded_before_week_board_with_hash_version():
    html = (FE / "pages" / "v2-training-plan.html").read_text()
    a = html.find('/js/v3-guided-draft.js?v=')
    b = html.find('/js/v2-plan-week-board.js?v=')
    assert 0 < a < b
    import hashlib
    v = re.search(r'/js/v3-guided-draft\.js\?v=([0-9a-f]{8})"', html).group(1)
    assert v == hashlib.sha1((FE / "js/v3-guided-draft.js").read_bytes()).hexdigest()[:8]


def test_missing_script_logs_a_console_error():
    js = (FE / "js/v2-plan-week-board.js").read_text()
    assert re.search(r"console\.error\([^)]*v3-guided-draft", js)
