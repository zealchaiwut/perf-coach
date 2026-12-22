"""#2317: readable quality ladders, step detail + set-current, confirm banner, 'Unconfirmed start' in drafts."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

from backend.services import ladder_state as ls
from backend.services import session_builder as sb

REPO = Path(__file__).resolve().parents[1]
JS = (REPO / "frontend/js/v3-season.js").read_text()
TH = {"threshold_pace": {"value": 300}, "cp": {"value": 300}}


class _Q:
    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def all(self): return []


class _S:
    def query(self, *a): return _Q()
    def rollback(self): pass


def _state(src):
    return {"threshold": {"slot": "threshold", "step": "T2", "source": src},
            "intervals": {"slot": "intervals", "step": "I2", "source": src},
            "race_pace": {"slot": "race_pace", "step": "R1", "source": src}}


def _panel(src):
    prof = {"thresholds": TH, "zones": None}
    sugg = {s: {"step": v["step"], "basis": "3 quality sessions, best 2026-12-01"} for s, v in _state(src).items()}
    with patch.object(ls, "ladder_overview", return_value=_state(src)), \
         patch("backend.services.athlete_profile.athlete_profile", return_value=prof), \
         patch.object(ls, "starting_step_suggestion", return_value=sugg):
        return ls.season_panel(_S(), "u", date(2026, 12, 21))


def test_now_and_next_in_words_with_pace_and_power():
    row = next(l for l in _panel("confirmed")["ladders"] if l["slot"] == "intervals")
    assert row["now_text"].startswith("I2 · ") and " at " in row["now_text"] and "/km" in row["now_text"] and " W" in row["now_text"]
    assert row["next_text"].startswith("I3 · ")


def test_step_detail_has_full_session_lines():
    st = _panel("confirmed")["ladders"][0]["steps"][0]["detail"]
    names = [x.split(" · ")[0] for x in st["lines"]]
    assert names[0] == "Warm-up" and names[-1] == "Cool-down" and st["minutes"] and st["title"]


def test_last_attempt_decision_fields():
    from types import SimpleNamespace
    w = SimpleNamespace(workout_date=date(2026, 12, 15), session_effort=6, name="x")
    ex = {"slot": "intervals", "step": "I2", "execution_pct": 92, "work_done_pct": 100, "reps_on_target": 5, "reps_total": 5}
    line = ls._last_line(w, ex)
    assert line["decision"] == "step up" and line["execution_pct"] == 92 and line["date_label"]


def test_banner_while_unconfirmed_and_gone_after_confirm():
    b = _panel("suggested")["banner"]
    assert b["text"] == "We suggest T2 · I2 · R1 from your last 8 weeks" and b["sources"]
    assert _panel("confirmed")["banner"] is None


def test_draft_says_unconfirmed_start_until_confirmed():
    _, why = sb.resolve_ladder_step("intervals", ("I1", "I2"), "I2", None, "suggested")
    assert why == "I2 · Unconfirmed start"
    sid, why = sb.resolve_ladder_step("intervals", ("I1", "I2"), "I2", None, "confirmed")
    assert sid == "I2" and why == "I2 · stored ladder step"


def test_one_summary_component_used_by_season_and_plan_settings():
    assert JS.count("function ladderSummaryHtml") == 1
    assert JS.count("ladderSummaryHtml(") >= 3  # def + season + settings
    assert "Set as current step" in JS and "Confirm" in JS and "Change" in JS


def test_no_ladder_maths_in_js():
    seg = JS[JS.index("function ladderSummaryHtml"):JS.index("function renderRaceList()")]
    for bad in ("Math.", " * ", " / "):
        assert bad not in seg
