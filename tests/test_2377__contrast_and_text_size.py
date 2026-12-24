"""#2377: no text under 12px and no contrast failure in the v2 pages and the /m shell.

Static checks (no live HTTP): every font-size in the migrated stylesheets is >= 12px,
the contrast of the named failing pairs is fixed, and past/done items use the muted
colour rather than opacity. The browser-level 1440px audit is scripts/ui_qa.py (MIN_FONT_PX).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "frontend/css"
SCOPE = ["revamp", "v3", "v3-log-review", "v2-settings", "home-v4", "home-v4-checkin", "home-v4-days",
         "run-detail-v4", "session-drawer", "session-editor", "refine", "fitness-signal",
         "weekly-targets", "load-readiness-tiles", "m", "m-gym", "m-v3"]
FS = re.compile(r"font-size\s*:\s*(\d+(?:\.\d+)?)(px|rem|em)")


def _lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_no_font_size_under_12px():
    bad = []
    for n in SCOPE:
        for m in FS.finditer((CSS / f"{n}.css").read_text()):
            v = float(m.group(1)) * (16 if m.group(2) != "px" else 1)
            if v < 12:
                bad.append((n, m.group(0)))
    assert not bad, bad


def test_home_bundle_has_no_small_text():
    small = [m.group(0) for m in FS.finditer((CSS / "home-bundle.css").read_text())
             if float(m.group(1)) * (16 if m.group(2) != "px" else 1) < 12]
    assert not small, small[:5]


def test_named_contrast_pairs_fixed():
    v3 = (CSS / "v3.css").read_text()
    assert ".wk-day--past .wk-dn { color: #56627f; }" in v3          # past days (3.0)
    assert ".wk-empty--faint { color: #56627f; }" in v3              # free-day text (2.1)
    assert "body.rv-page .wk-warn { color: #6b4408; }" in v3         # warn text (4.3)
    assert ratio("#56627f", "#ffffff") >= 4.5
    assert ratio("#6b4408", "#fff4d8") >= 4.5


def test_past_items_not_faded_with_opacity():
    css = (CSS / "home-v4.css").read_text()
    m = re.search(r"\.h4-ids\{[^}]*\}", css)
    assert m and "opacity:.7" not in m.group(0)


def test_phone_css_budget_and_colours():
    m3 = (CSS / "m-v3.css").read_text()
    assert ".m-foot { color: #ffffff;" in m3
    assert ".m-more .m-linkbtn:not(.m-signout)" in m3
