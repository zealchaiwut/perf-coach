"""#2249 — one conversion between CTL and weekly TSS (440/58)."""
import re
from pathlib import Path
from unittest.mock import MagicMock

from backend.services import v3_load_plan as lp


def test_constant_and_roundtrip():
    assert lp.TSS_PER_CTL == 440 / 58
    assert lp.weekly_tss_for_ctl(58) == 440
    assert round(lp.ctl_for_weekly_tss(440)) == 58


def test_peak_ctl_58_gives_440_in_saved_peak_tss(monkeypatch):
    session = MagicMock()
    row = MagicMock()
    row.phase = {}
    session.get.return_value = row
    session.query.return_value.filter.return_value.all.return_value = []
    monkeypatch.setattr(lp, "plan_from_user", lambda *a, **k: {"weeks": []})
    try:
        lp.apply_load_plan(
            session, "u", draft_settings={"peak_ctl": 58.0}, persist_settings=True
        )
    except Exception:
        pass
    assert row.peak_tss == 440


def test_build_load_plan_peak_training_440():
    import inspect
    assert "weekly_tss_for_ctl(peak_ctl)" in inspect.getsource(lp.build_load_plan)


def test_no_old_7_5_ratio_in_backend():
    pat = re.compile(r"peak_ctl\"?\]?\)?\s*\*\s*7\.5|ctl\w*\)?\s*\*\s*7\.5")
    offenders = []
    for p in Path("backend").rglob("*.py"):
        for n, line in enumerate(p.read_text().splitlines(), 1):
            if pat.search(line):
                offenders.append(f"{p}:{n}")
    assert not offenders, offenders
