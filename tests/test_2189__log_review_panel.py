"""#2189: Log review panel on the shared drawer parts, with motion. Static + in-process only (no HTTP)."""
import re
from pathlib import Path

from backend.services.home_cache import should_invalidate
from backend.services.review_queue import review_queue_dict

R = Path(__file__).resolve().parents[1]
JS = (R / "frontend/js/v3-log-review.js").read_text()
CSS = (R / "frontend/css/v3-log-review.css").read_text()
V3 = (R / "frontend/css/v3.css").read_text()
HTML = (R / "frontend/pages/v2-training-log.html").read_text()


def test_header_progress_skip_close():
    assert '" of " + total' in JS
    assert "v3-review-skip" in JS and "v3-review-save" in JS and "v3-review-notes" in JS


def test_card_uses_shared_parts():
    for k in ("sd-name", "V2SessionTags", "Not on the plan", "PLAN · SUGGESTED"):
        assert k in JS, k
    assert "Counts for" not in JS and "Unplanned" not in JS
    assert "Save" in JS and "Skip" in JS


def test_old_panel_removed():
    for k in (".v3-rv-", ".v3-dot", ".v3-review-grid"):
        assert k not in V3
    for k in ("v3-rv-", "v3-dot", "MAXDOTS", "Done · next", "Skip review"):
        assert k not in JS
    assert "/css/v3-log-review.css" in HTML


def test_motion_transform_opacity_only_and_reduced_motion():
    for k in ("lr-exit-left", "lr-exit-down", "lr-check", "lr-enter", "lr-press", "lr-dropin", "lr-breathe"):
        assert k in CSS or k in JS
    assert "prefers-reduced-motion: reduce" in CSS and "reduced()" in JS
    anim = "".join(re.findall(r"(?:transition|animation)[^;]*;", CSS))
    for bad in ("width", "height", "left:", "top:", "margin"):
        assert bad not in re.sub(r"@keyframes[^{]*", "", anim)
    for ms in re.findall(r"(\d+)ms", CSS):
        assert 250 <= int(ms) <= 700


def test_done_state_closes_after_1500ms_or_click():
    assert "All reviewed ✓" in JS and "1500" in JS and "lr-all" in JS


def test_keyboard_and_endpoints():
    for k in ("ArrowUp", "ArrowDown", "Escape", '"Enter"', "/api/workouts/review-queue", "/review", '"p"', '"s"'):
        assert k in JS, k
    assert "alert(" not in JS and "confirm(" not in JS


def test_text_not_under_11px():
    for px in re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", CSS):
        assert float(px) >= 11


def test_review_write_invalidates_home_cache():
    assert should_invalidate("POST", "/api/workouts/abc/review")
    assert should_invalidate("PATCH", "/api/workouts/abc")


def test_queue_item_carries_source_and_race_name():
    from types import SimpleNamespace as NS
    from datetime import date
    w = NS(id="1", name="Night Run", workout_type="run", run_subtype=None, workout_date=date(2026, 12, 13), distance_km=21.7,
           duration_seconds=8760, tss=148, session_effort=None, remarks=None, source="strava", reviewed_at=None,
           strava_activity_pk=None, stryd_activity_pk=None, start_time=None)
    d = review_queue_dict(w, None, None)
    assert d["source"] == "Strava" and d["tss"] == 148 and d["km"] == 21.7
