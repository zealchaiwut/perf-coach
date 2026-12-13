"""
Tests for issue #394: Mobile-optimize daily metrics fast-log flow
Static file checks (HTML source + JS source) unless noted otherwise.
"""
import pathlib

import pytest

ROOT = pathlib.Path(__file__).parent.parent
HTML = ROOT / "frontend" / "pages" / "home.html"
JS   = ROOT / "frontend" / "js"  / "home.js"


@pytest.fixture(scope="module")
def html():
    return HTML.read_text()


@pytest.fixture(scope="module")
def js():
    return JS.read_text()


# ── AC1: single-column, large-tap-target mobile form ─────────────────────────









# ── AC2: exact field order ────────────────────────────────────────────────────



























# ── AC3: stepper buttons + bounds ─────────────────────────────────────────────

































# ── AC4: segmented pills for energy and mood ──────────────────────────────────











# ── AC5: inline Save button visible at bottom ─────────────────────────────────





# ── AC6: auto-save debounce on blur ──────────────────────────────────────────







# ── AC7: non-blocking 'Saved' toast ≥2 seconds ───────────────────────────────







# ── AC8: 'Log today' CTA banner ──────────────────────────────────────────────











# ── AC9: tapping CTA opens form directly ─────────────────────────────────────





# ── AC10: backend field verification (read-only) ─────────────────────────────

def test_ac10_backend_accepts_resting_hr():
    """Backend DailyMetricBody must have resting_hr."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    assert cls_idx != -1
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "resting_hr" in cls_body, "DailyMetricBody must have resting_hr"


def test_ac10_backend_accepts_hrv():
    """Backend DailyMetricBody must have hrv."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "hrv" in cls_body, "DailyMetricBody must have hrv"


def test_ac10_backend_accepts_sleep_hours():
    """Backend DailyMetricBody must have sleep_hours."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "sleep_hours" in cls_body, "DailyMetricBody must have sleep_hours"


def test_ac10_backend_accepts_energy():
    """Backend DailyMetricBody must have energy."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "energy" in cls_body, "DailyMetricBody must have energy"


def test_ac10_backend_accepts_mood():
    """Backend DailyMetricBody must have mood."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "mood" in cls_body, "DailyMetricBody must have mood"


def test_ac10_backend_accepts_notes():
    """Backend DailyMetricBody must have notes."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "notes" in cls_body, "DailyMetricBody must have notes"


def test_ac10_backend_missing_weight_kg():
    """DailyMetricBody must NOT have weight_kg — verified discrepancy for issue #394."""
    main_py = (ROOT / "backend" / "main.py").read_text()
    cls_idx = main_py.find("class DailyMetricBody")
    assert cls_idx != -1
    cls_body = main_py[cls_idx:cls_idx + 500]
    assert "weight_kg" not in cls_body, \
        "DailyMetricBody must NOT contain weight_kg; " \
        "discrepancy: /api/daily-metrics does not accept weight_kg but the form includes it"


# ── AC11: design tokens and typography ───────────────────────────────────────







