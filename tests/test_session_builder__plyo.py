"""#2277 T-1: plyo step by block week; removed on feet >= 2 or a real calf/achilles/shin note."""
from datetime import date

from backend.services import session_builder as sb
from backend.services.week_draft import draft_week

WS = date(2027, 1, 18)


def test_step_by_block_week():
    assert [sb.plyo_step("build", s) for s in ("early", "mid", "late")] == ["P1", "P2", "P3"]
    assert sb.plyo_step("taper", None) is None


def _ctx(**inputs):
    th = {"cp": {"value": 297}, "threshold_pace": {"value": 360}}
    prof = {"thresholds": th, "zones": None, "history": {}, "strength": {},
            "inputs": {"checkin": inputs.get("checkin"), "pain_flags": inputs.get("pain", [])}}
    return {"profile": prof, "ladder_state": {"intervals": "I3", "threshold": "T3"}, "history": [],
            "tsb": None, "today": date(2026, 12, 21)}


def _plyo(specs):
    return [s for s in specs if s["session_type"] == "plyo"]


def test_plyo_present_then_removed_by_feet_or_pain():
    kw = dict(phase="build", training_tss=329, stage="mid", threshold_pace=360)
    assert _plyo(draft_week(WS, layer2=_ctx(), **kw))[0]["structure"]["ladder_step"] == "P2"
    assert not _plyo(draft_week(WS, layer2=_ctx(checkin={"feet": 2}), **kw))
    assert not _plyo(draft_week(WS, layer2=_ctx(pain=[{"area": "calf", "severity": "real"}]), **kw))
