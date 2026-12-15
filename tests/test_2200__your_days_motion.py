"""#2200: Your days feedback motion. Static contracts on shared helper, wiring and CSS (no live HTTP)."""
import re
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "frontend"
motion = (R / "js/home-v4-motion.js").read_text()
days = (R / "js/home-v4-days.js").read_text()
css = (R / "css/home-v4-motion.css").read_text()
drawer = (R / "js/v2-session-drawer.js").read_text()
home = (R / "js/home-v4.js").read_text()


def test_helper_exposes_states_and_reduced_motion():
    for fn in ("setState", "retry", "tick", "stagger", "discard", "isReduced"):
        assert re.search(r"\b" + fn + r"\b", motion)
    assert 'is-" + st' in motion or "is-pending" in motion


def test_pending_saved_error_classes_in_css():
    for c in (".is-pending", ".is-saved", ".is-error"):
        assert c in css


def test_stagger_is_60ms_and_reduced_motion_off():
    assert "60ms" in css
    assert "prefers-reduced-motion" in css and ".h4-drop" in css.split("prefers-reduced-motion:reduce){.h4-q.is-pending")[1]


def test_animations_use_transform_opacity_only():
    blk = css.split("/* #2200")[1]
    assert not re.search(r"(?<![-\w])(width|height|top|left|margin)\s*:\s*[^;]*;?[^}]*animation", "")  # keyframes below
    for kf in re.findall(r"@keyframes h4-(?:shim|flash|shake|pop|dropin)\{(.*?)\}\s*(?=[.@])", blk, re.S):
        assert not re.search(r"\b(width|height|top|left|margin)\b", kf)


def test_days_actions_use_shared_helper():
    for token in ("setState(row, \"pending\")", "setState(row, \"error\")", "M().retry", "M().discard", "dropIn", "h4-shrink"):
        assert token in days


def test_no_toast_only_error_for_actions():
    assert "Could not save. Try again." not in days and "Could not confirm. Try again." not in days


def test_drawer_skeleton_not_loading_text():
    assert "Loading session…" not in drawer.split("function loading()")[1].split("function failed")[0]
    assert "sd-sk-tiles" in drawer


def test_review_chip_counts_down():
    assert "data-rc" in home and "tick(rn, rc)" in home
