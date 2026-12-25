"""#2057 — footer shows planned longest run; readiness bar fills left to right."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_readiness_bar_fills_by_done_count():
    js = (ROOT / "frontend/js/v2-performance.js").read_text()
    # #2390: the segment bar is replaced by "N of M done" in the heading, open items first, done ones closed
    assert 'done + " of " + total + " done"' in js
    assert "data-readiness-done" in js


def test_footer_prefers_planned_longest_and_shows_so_far():
    js = (ROOT / "frontend/js/v3-season.js").read_text()
    assert "planned_longest_km" in js and "Longest so far" in js and "(planned)" in js


def test_summary_exposes_planned_longest_run():
    from backend.services import season_overview as so
    from types import SimpleNamespace

    class Q:
        def filter(self, *a, **k): return self
        def all(self):
            return [
                SimpleNamespace(structure={"distance_km": 21.1}, planned_date=__import__("datetime").date(2026, 1, 3)),
                SimpleNamespace(structure={"blocks": [{"distance_km": 34}]}, planned_date=__import__("datetime").date(2027, 2, 7)),
                SimpleNamespace(structure=None, planned_date=__import__("datetime").date(2027, 2, 8)),
            ]

    class S:
        def query(self, *a): return Q()

    out = so._planned_longest_run(S(), "u", None, None)
    assert out == {"km": 34.0, "date": "2027-02-07"}


def test_estimate_tile_renders_guard_note():
    js = (ROOT / "frontend/js/v2-season-road.js").read_text()
    assert "data-estimate-guard" in js and "Capped by recent results" in js
