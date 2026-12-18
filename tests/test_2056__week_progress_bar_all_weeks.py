"""#2056 — every week gets a TSS bar + km; tick/over-under only with a target;
future weeks show 'Target N' only; over-target is amber."""
import re
from datetime import date
from pathlib import Path

from backend.services.training_month import _week_target_meta

TODAY = date(2026, 12, 6)
JS = Path("frontend/js/v2-training-log.js").read_text()
CSS = Path("frontend/css/revamp.css").read_text()


def test_past_week_without_target_has_no_meta_but_is_started():
    m = _week_target_meta({"week_start": "2026-11-23", "tss_total": 288}, TODAY)
    assert m["target_tss"] is None and m["delta"] is None and m["started"] is True


def test_future_week_returns_target_only_no_deficit():
    m = _week_target_meta({"week_start": "2026-12-14", "tss_total": 0, "target_tss": 210}, TODAY)
    assert m["target_tss"] == 210.0
    assert m["started"] is False
    assert m["delta"] is None and m["tone"] is None and m["bar_pct"] is None


def test_current_week_still_has_delta():
    m = _week_target_meta({"week_start": "2026-11-30", "tss_total": 262, "target_tss": 334}, TODAY)
    assert m["started"] is True and m["delta"] == -72.0


def test_week_totals_are_tss_and_km_only_2121():
    # #2121 supersedes #2056's bars/target captions: no target, under/over or tick text.
    assert "rv-month-target-tick" not in JS
    assert "cap = 'Target ' + tgtN;" not in JS
    assert "' over'" not in JS and "' under'" not in JS
    assert "rv-month-week-lines" in JS and "' TSS</span>" in JS and "' km</span>" in JS


def test_list_header_has_no_target_label_2121():
    assert "label = 'Target ' + Math.round(tnum);" not in JS
    assert "rv-log-wkbar-ml" not in JS
    assert JS.count("rv-log-wkbar-tick") == 0


def test_over_target_is_amber_not_red_or_orange():
    for sel in (".rv-log-wkbar-fill--over", ".rv-month-target-bar--over > span"):
        m = re.search(re.escape(sel) + r"[^{]*\{([^}]*)\}", CSS)
        assert m, sel
        assert "#ffb27a" not in m.group(1).lower()
        assert re.search(r"#(f5b82e|ca8a04)", m.group(1).lower())
    assert "#ffb27a" not in re.search(r"rv-log-wkbar-over \{[^}]*\}", CSS).group(0)
