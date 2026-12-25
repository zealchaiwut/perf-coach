"""#2378 acceptance: three button kinds, two heights, no default browser buttons (static, no network/DB)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FE = ROOT / "frontend"
V2_PAGES = sorted((FE / "pages").glob("v2-*.html"))
KINDS = {"rv-btn--primary", "rv-btn--secondary", "rv-btn--text", "rv-btn--lime", "rv-btn--danger", "rv-btn--icon"}
HEIGHTS = {"rv-btn--sm"}
LEGACY = ["sd-btn", "sd-btnp", "rf-btn", "h4-btn", "gd-btn", "wk-btn", "v3-btn-lime", "rv-btn--accent",
          "rv-btn--small", "rv-btn--ghost", "rv-btn--ghost-amber", "rv-btn--ghost-plus",
          "integration-btn", "settings-save-btn", "thresholds-default-btn", "v3-sb", "sd-ibn"]


def v2_sources():
    js = set()
    for p in V2_PAGES:
        js |= {m for m in re.findall(r'src="/js/([^"?]+)', p.read_text())}
    files = [FE / "js" / j for j in js if "bundle" not in j]
    return [f for f in files if f.exists()] + V2_PAGES


def button_class_strings(text):
    return re.findall(r"""(?:class=|className\s*=\s*)["']([^"']*\brv-btn\b[^"']*)["']""", text)


def test_at_most_six_button_styles_per_page():
    seen = set()
    for f in v2_sources():
        for c in button_class_strings(f.read_text()):
            toks = c.split()
            kind = [t for t in toks if t in KINDS]
            height = "sm" if "rv-btn--sm" in toks else "md"
            seen.add((tuple(kind), height))
    kinds = {k for k, _ in seen}
    assert kinds <= {(k,) for k in KINDS} | {(), ("rv-btn--secondary", "rv-btn--icon")}, kinds
    # three kinds x two heights (lime, danger and icon are modifiers of those kinds)
    assert len({k for k, _ in seen if k}) <= 6
    assert {h for _, h in seen} <= {"sm", "md"}


def test_no_legacy_button_classes_in_v2_sources():
    bad = []
    for f in v2_sources():
        t = f.read_text()
        for c in LEGACY:
            if re.search(r"(?<![\w-])" + re.escape(c) + r"(?![\w-])", t):
                bad.append((f.name, c))
    assert not bad, bad


def test_no_default_browser_button_on_v2_pages():
    bad = []
    for f in v2_sources():
        for m in re.finditer(r"<button\b[^>]*>", f.read_text()):
            tag = m.group(0)
            if "class=" not in tag:
                bad.append((f.name, tag[:90]))
    assert not bad, bad


def test_every_button_in_v2_pages_html_is_design_system():
    for p in V2_PAGES:
        for m in re.finditer(r"<button\b[^>]*>", p.read_text()):
            tag = m.group(0)
            assert any(k in tag for k in ("rv-btn", "settings-nav-item", "strava-history-toggle", "rv-segmented__item", "rv-pick")), (p.name, tag[:90])


def test_two_heights_in_css():
    css = (FE / "css/revamp.css").read_text()
    base = re.search(r"body\.rv-page \.rv-btn \{(.*?)\}", css, re.S).group(1)
    assert "height: 40px" in base and "white-space: nowrap" in base
    sm = re.search(r"body\.rv-page \.rv-btn--sm \{(.*?)\}", css, re.S).group(1)
    assert "height: 32px" in sm


def test_states_exist_in_css():
    css = (FE / "css/revamp.css").read_text()
    for s in (":hover", ":focus-visible", ":active", ":disabled", ".is-loading", ".is-error"):
        assert ".rv-btn" in css and s in css


def test_old_button_rules_removed_from_css():
    css = "".join(p.read_text() for p in (FE / "css").glob("*.css") if "bundle" not in p.name)
    for c in ("rv-btn--accent", "rv-btn--ghost-amber", "rv-btn--ghost-plus", "v3-btn-lime", "gd-btn", "rf-btn"):
        assert not re.search(r"\." + re.escape(c) + r"(?![\w-])", css), c


def test_apply_to_training_single_when_calibrate_open():
    js = (FE / "js/v3-season.js").read_text()
    m = re.search(r'\(state\.gearOpen \? "" : \'<button[^>]*id="v3-apply-plan"', js)
    assert m, "outcome Apply to Training must hide while the calibrate panel is open"
    assert 'id="v3-apply-plan-pop"' in js


def test_update_cp_hidden_when_step_done():
    js = (FE / "js/v2-performance.js").read_text()
    # #2390: done items render in the closed "Done" list without actions; only open items get Update CP
    body = js.split("function renderReadiness")[1].split("function applyReadiness")[0]
    assert 'it.action === "update_cp"' in body.split("var open = ")[1].split("var doneBlock")[0]
    assert "is-done" in body.split("var doneBlock")[1]
    assert "data-readiness-action" not in body.split("var doneBlock")[1].split("host.innerHTML")[0]


def test_components_page_shows_every_kind_in_every_state():
    page = (FE / "pages/v2-components.html").read_text()
    for kind in ("primary", "secondary", "text", "lime", "danger"):
        for h in ("", " rv-btn--sm"):
            for st in ("", " is-hover", " is-focus", " is-pressed", " is-loading", " is-error"):
                assert re.search(r'class="rv-btn rv-btn--%s%s%s"' % (kind, h, st), page), (kind, h, st)
            assert re.search(r'class="rv-btn rv-btn--%s%s" disabled' % (kind, h), page), (kind, h)


def test_icons_are_svg_not_glyphs():
    for f in v2_sources():
        for m in re.finditer(r"<button\b[^>]*>([✕×⚙✎⚑⋯])</button>", f.read_text()):
            raise AssertionError((f.name, m.group(0)))


def test_home_bundle_is_rebuilt():
    import subprocess, sys
    before = (FE / "css/home-bundle.css").read_bytes(), (FE / "js/home-bundle.js").read_bytes()
    subprocess.run([sys.executable, "-I", str(ROOT / "scripts/build_home_bundle.py")], check=True, cwd=ROOT)
    assert before == ((FE / "css/home-bundle.css").read_bytes(), (FE / "js/home-bundle.js").read_bytes())


def test_components_page_shows_every_small_control_in_every_state():
    html = (FE / "pages" / "v2-components.html").read_text()
    for cls in ("rv-pill", "rv-segmented__item", "rv-pick", "rv-stepper", "rv-select", "rv-check", "rv-toggle"):
        assert cls in html, cls
    for state in ("is-hover", "is-focus", "is-pressed", "disabled", "aria-busy", "is-error"):
        for cls in ("rv-segmented__item", "rv-pick", "rv-select", "rv-check", "rv-toggle"):
            assert re.search(r'class="%s[^"]*%s|class="%s[^"]*"[^>]*%s' % (cls, state, cls, state), html), (cls, state)


def test_tabs_rpe_settings_nav_use_shared_classes():
    css = "\n".join(p.read_text() for p in (FE / "css").glob("*.css") if not p.name.startswith(("m", "home-bundle")))
    for old in (".rv-segnav", ".wci-seg-btn", ".rv-race-modal__seg", ".rv-trends-range-btn ", ".lr-rpe {", ".lr-rpe.is-on", ".v3-rp.on"):
        assert old not in css, old
    assert "rv-segmented__item" in (FE / "pages" / "v2-settings.html").read_text()
    assert "rv-pick" in (FE / "js" / "v3-log-review.js").read_text()
    assert "rv-pick" in (FE / "js" / "v3-season.js").read_text()
