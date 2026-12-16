"""#2222 format lint — static scan (Playwright/UAT unavailable in-process; no live HTTP).

Scans the rendered-page sources for the banned patterns, plus a two-screen
consistency check that the backend and frontend loads helpers agree.
"""
import re
from pathlib import Path

from backend.services.score_format import display_tss, format_load_kg

ROOT = Path(__file__).resolve().parent.parent
FE = ROOT / "frontend"


def _read(p):
    return (FE / p).read_text(encoding="utf-8")


def test_source_badges_use_icons_not_letters():
    for p in ("js/lib/session-card.js", "js/home-bundle.js"):
        s = _read(p)
        assert "Strava: 'S'" not in s and "Stryd: 'D'" not in s, p
        assert "<svg viewBox" in s and "_SV + " in s, p


def test_e1rm_one_decimal_via_shared_helper():
    s = _read("js/training.js")
    assert "formatLoadKg" in s
    assert "Math.round(topW * (1 + topReps / 30))" not in s
    assert "formatLoadKg" in _read("js/lib/training-format.js")


def test_no_dot_zero_tss_rendered_in_js():
    pat = re.compile(r"toFixed\(1\)[^;\n]*['\"] ?TSS|TSS[^;\n]*toFixed\(1\)")
    for p in ("js/home-v4.js", "js/lib/session-card.js", "js/v2-training-log.js", "js/home-v4-lower.js"):
        assert not pat.search(_read(p)), p


def test_two_screen_consistency_backend_vs_frontend_rounding():
    # Same value on the server (Home card) and client (session card) formats identically.
    for v in (29.0, 118.0, 36.4):
        assert display_tss(v) == f"{round(v)} TSS"
    assert format_load_kg(13.33) == "13.3 kg"
    sc = _read("js/lib/session-card.js")
    assert "Math.round(c.tss) + ' TSS'" in sc
