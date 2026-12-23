"""#2338 AC3: a test fails when two pages load the same script with different versions; versions are content hashes."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import stamp_asset_versions as sav  # noqa: E402

REF = re.compile(r'(?:src|href)="(/(?:js|css)/[^"?]+)\?v=([^"]+)"')


def _refs():
    out = {}
    for p in sav.pages():
        for path, v in REF.findall(p.read_text(encoding="utf-8")):
            out.setdefault(path, {}).setdefault(v, []).append(p.name)
    return out


def test_no_script_loaded_with_two_versions():
    bad = {k: v for k, v in _refs().items() if len(v) > 1}
    assert not bad, f"same file, different ?v= across pages: {bad}"


def test_versions_are_content_hashes():
    for path, vs in _refs().items():
        want = sav.content_version(path)
        if want:
            assert list(vs) == [want], f"{path} stale: {list(vs)} != {want}; run scripts/stamp_asset_versions.py"


def test_checker_detects_drift():
    html = '<script src="/js/lib/session-card.js?v=20261213a"></script>'
    assert sav.stamp(html) != html


def test_session_card_has_no_slot_pill():
    js = (ROOT / "frontend/js/lib/session-card.js").read_text()
    assert "slotHtml" not in js and "sc-slotrow" not in js


def test_sw_serves_unavailable_page_for_desktop():
    sw = (ROOT / "frontend/sw.js").read_text()
    assert "Server unavailable" in sw and "Retry" in sw and 'req.mode === "navigate"' in sw
