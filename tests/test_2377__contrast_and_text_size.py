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


DRAWERS = ["session-drawer", "session-editor", "refine", "run-detail-v4"]  # drawers, editor, dialogs


def test_drawers_editor_dialogs_in_scope_and_clean():
    for n in DRAWERS:
        assert n in SCOPE
        text = (CSS / f"{n}.css").read_text()
        small = [m.group(0) for m in FS.finditer(text)
                 if float(m.group(1)) * (16 if m.group(2) != "px" else 1) < 12]
        assert not small, (n, small)


def test_past_done_skipped_use_muted_colour_not_opacity():
    muted = "#56627f"
    pairs = {
        "revamp": [".rv-month-day--out .rv-month-card", ".rv-readiness-row.is-done", ".rv-sess--skipped"],
        "v3": [".v3-month-card--dim", ".sc--skipped", ".v3-gl-step.future"],
        "m-v3": [".sc--skipped"],
    }
    for f, sels in pairs.items():
        text = (CSS / f"{f}.css").read_text()
        for sel in sels:
            m = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", text)
            assert m, (f, sel)
            assert muted in m.group(1) and "opacity" not in m.group(1), (f, sel)
    rev = (CSS / "revamp.css").read_text()
    for sel in ["rv-session--skipped", "rv-sess--missed"]:
        m = re.search(sel + r"\s*\{([^}]*)\}", rev)
        assert m and "opacity" not in m.group(1), sel


def test_mono_not_used_for_sentences():
    v3 = (CSS / "v3.css").read_text()
    rules = re.findall(r"^\.sc-line--struct\s*\{([^}]*)\}", v3, re.M)
    assert rules and "Inter Tight" in rules[-1]
    ex = re.search(r"\.sc-ex-row\s*\{([^}]*)\}", v3).group(1)
    assert "JetBrains" not in ex  # exercise names stay Inter Tight; only the <b> numbers are mono


def test_drawer_label_and_empty_colours_meet_contrast():
    sd = (CSS / "session-drawer.css").read_text()
    assert re.search(r"\.sd-tile i \{[^}]*color: #56627f", sd)
    assert "#8792a8" not in sd
    assert ".fst-sc.is-empty { color: #56627f; }" in (CSS / "fitness-signal.css").read_text()
    assert ratio("#56627f", "#ffffff") >= 4.5
    assert ratio("#ffffff", "#1f3b8a") >= 4.5  # STRYD pill
    assert ".rd4-pill--stryd { background: #1f3b8a;" in (CSS / "run-detail-v4.css").read_text()


def test_overlay_audit_script_covers_drawers_editor_dialogs():
    src = (ROOT / "scripts/ui_qa_overlays.py").read_text()
    for needle in ("session drawer", "editor", "dialog", "1440"):
        assert needle in src
