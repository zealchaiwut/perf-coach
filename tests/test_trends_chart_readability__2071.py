"""#2071 Trends: legend matches chart, honest chip colours."""
from pathlib import Path

from backend.services import revamp_trends as rt

JS = (Path(__file__).resolve().parents[1] / "frontend/js/v2-training-trends.js").read_text()


def test_ground_contact_worse_is_amber():
    # GCT rose 12.2 ms: worse, even though the sign is "+"
    assert rt.delta_tone(262.2, 250.0, "gct_ms") == "worse"
    assert rt.delta_tone(240.0, 250.0, "gct_ms") == "good"


def test_higher_better_metrics():
    assert rt.delta_tone(310, 300, "easy_power_w") == "good"
    assert rt.delta_tone(290, 300, "easy_power_w") == "worse"
    assert rt.delta_tone(300, 300, "easy_power_w") == "flat"


def test_chip_uses_tone_not_sign():
    assert "tone === \"worse\"" in JS
    assert 'indexOf("+")' not in JS


def test_every_legend_item_is_conditional_on_being_drawn():
    assert "planned.length ? " in JS and "hasTaper ?" in JS
    assert 'data-series="planned-ctl"' in JS and "data-phase" in JS


def test_weekly_load_km_and_target_and_no_small_text():
    assert '" km"' in JS
    assert "target_tss" in JS
    import re
    assert not re.findall(r'font-size="(?:[0-9]|10)"', JS)


def test_payload_exposes_planned_ctl_and_races():
    import inspect
    src = inspect.getsource(rt.trends_payload)
    assert "planned_ctl" in src and "races" in src
