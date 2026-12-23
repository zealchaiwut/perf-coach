"""#2345: one modal session drawer (dim, outside-click close, scroll lock, single Draft chip)."""
import json, pathlib, shutil, subprocess
import pytest

R = pathlib.Path(__file__).resolve().parent.parent / "frontend"
CTRL = (R / "js/v2-session-drawer.js").read_text()
VIEW = R / "js/lib/session-drawer-view.js"
NODE = shutil.which("node")


def test_sd_pass_removed_everywhere():
    assert "sd-pass" not in CTRL
    for c in ("session-drawer.css", "home-bundle.css"):
        assert "sd-pass" not in (R / "css" / c).read_text()


def test_backdrop_click_closes_only_on_backdrop_itself():
    assert "e.backdrop.onclick = onBackdrop" in CTRL
    assert "ev.target === ev.currentTarget" in CTRL


def test_body_scroll_locked_and_restored():
    assert "document.body.style.overflow = 'hidden'" in CTRL
    assert "S.prevOverflow" in CTRL


def test_escape_ignores_overlays_above():
    assert ".v2-inline-confirm" in CTRL and "defaultPrevented" in CTRL


def test_no_drag_hint_and_no_dragstart_close():
    assert "drag the card" not in VIEW.read_text()
    assert "dragstart" not in CTRL


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_draft_shows_only_draft_chip():
    js = ("global=globalThis;require(%s);var V=globalThis.SessionDrawerView;"
          "console.log(V.body('planned',%s))")
    d = dict(typeLabel="Easy run", draft=True, sourceLabel="", name="x", date="2026-12-24", sections=[])
    out = subprocess.run([NODE, "-e", "var window=globalThis;" + js % (json.dumps(str(VIEW)), json.dumps(d))],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "Draft" in out.stdout and "Planned" not in out.stdout and "Mine" not in out.stdout
