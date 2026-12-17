"""#2223: week arrows together, Trends load width, Home empty states (static contracts)."""
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "frontend"
rd = lambda p: (R / p).read_text(encoding="utf-8")


def test_week_arrows_sit_together_before_title():
    js = rd("js/v2-plan-week-board.js")
    i, j, t = js.index('id="v2-week-prev"'), js.index('id="v2-week-next"'), js.index('class="wk-nav-t"')
    assert i < j < t


def test_trends_weekly_load_full_width_when_alone():
    js = rd("js/v2-training-trends.js")
    assert "rv-trends-mid--single" in js
    for c in ("css/revamp.css", "css/home-bundle.css"):
        assert "rv-trends-mid--single" in rd(c)


def test_checkin_empty_trend_prompt():
    for f in ("js/home-v4-checkin.js", "js/home-bundle.js"):
        assert "Log a weight to start your trend" in rd(f)


def test_anchor_trend_only_when_series_present():
    for f in ("js/home-v4-lower.js", "js/home-bundle.js"):
        assert "(f.trend || []).length >= 2" in rd(f)
