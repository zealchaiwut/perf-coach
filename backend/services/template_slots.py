"""Slot tags on workout templates (#2278): the drafting engine picks strength / plyo templates by tag.

One query per draft (no query in a loop). Missing tag -> caller keeps its built-in fallback.
"""
from __future__ import annotations

from typing import Any, Optional

SLOT_TAGS = ("strength_a", "strength_b", "strength_light", "plyo_p1", "plyo_p2", "plyo_p3", "plyo_p4")


def valid_tag(tag: Optional[str]) -> bool:
    return tag is None or tag in SLOT_TAGS


def _sections(t) -> list[dict]:
    v2 = getattr(t, "session_v2", None) or {}
    secs = v2.get("sections") if isinstance(v2, dict) else None
    if secs:
        return list(secs)
    exs = []
    for ex in (t.exercises or []):
        if not isinstance(ex, dict) or not ex.get("name"):
            continue
        sets = ex.get("sets")
        n = int(sets) if isinstance(sets, (int, float)) and sets else 1
        row: dict[str, Any] = {}
        if ex.get("reps") is not None:
            row["reps"] = ex.get("reps")
        if ex.get("rpe") is not None:
            row["rpe"] = ex.get("rpe")
        exs.append({"name": ex["name"], "sets": [dict(row) for _ in range(n)]})
    return [{"type": "straight", "params": {}, "exercises": exs}] if exs else []


def template_spec(t) -> Optional[dict[str, Any]]:
    """Template -> the dict shape week_draft's built-in templates use."""
    secs = _sections(t)
    if not secs:
        return None
    return {
        "duration_minutes": 40,
        "target_tss": float(t.tss_estimate) if t.tss_estimate is not None else 20.0,
        "sections": secs,
        "template_id": str(t.id),
        "template_name": t.name,
    }


def load_tagged(session, user_id) -> dict[str, dict[str, Any]]:
    """{tag: template spec} for the user's tagged templates (newest wins per tag). One query."""
    if session is None or user_id is None:
        return {}
    from backend.models import WorkoutTemplate

    rows = (session.query(WorkoutTemplate)
            .filter(WorkoutTemplate.user_id == user_id, WorkoutTemplate.slot_tag.isnot(None))
            .order_by(WorkoutTemplate.created_at.asc()).all())
    out: dict[str, dict[str, Any]] = {}
    for t in rows:
        spec = template_spec(t)
        if spec:
            spec["name"] = t.name
            out[t.slot_tag] = spec
    return out


def pick_strength(tagged: dict, *, light: bool, index: int = 0) -> Optional[tuple[str, dict]]:
    """Light in taper; A/B alternate otherwise. Falls back to whichever of A/B exists."""
    if light:
        order = ["strength_light"]
    else:
        order = ["strength_a", "strength_b"] if index % 2 == 0 else ["strength_b", "strength_a"]
    for tag in order:
        if tag in tagged:
            return tag, tagged[tag]
    return None


def pick_plyo(tagged: dict, step: str = "P1") -> Optional[dict]:
    return tagged.get("plyo_" + step.lower())


def fallback_strength_spec(variant: str) -> dict:
    """Last resort (X-4): slot_catalog.FALLBACK_STRENGTH as a section spec, flagged so the card shows the notice."""
    from backend.services import slot_catalog

    from backend.services.session_schema import strength_estimate

    f = slot_catalog.FALLBACK_STRENGTH[variant]
    exs = []
    for e in f["exercises"]:
        row = ({"time_s": e["hold_s"]} if "hold_s" in e
               else {"reps": e["reps"], **({"rpe": e["rpe"]} if e.get("rpe") else {})})
        if e.get("side"):
            row["side"] = e["side"]
        exs.append({"name": e["name"], "sets": [dict(row) for _ in range(int(e["sets"]))]})
    secs = [{"type": "straight", "params": {}, "exercises": exs}]
    minutes, tss = strength_estimate(secs, slot_catalog.BASIC_TEMPLATE_RPE)  # #2346 calculated, never stored on the template
    return {"duration_minutes": minutes, "target_tss": float(tss),
            "sections": secs,
            "name": {"A_lower": "Strength A · lower", "B_upper_core": "Strength B · upper/core",
                     "light": "Light strength"}[variant],
            "template_fallback": True}


def fallback_plyo_spec() -> dict:
    from backend.services import slot_catalog

    st = slot_catalog.get_step("P1")
    exs = [{"name": n, "sets": [{"reps": int(st["work"])} for _ in range(int(st["reps"]))]} for n in st["exercises"]]
    return {"duration_minutes": 20, "target_tss": 15.0,
            "sections": [{"type": "straight", "params": {}, "exercises": exs}],
            "name": "Plyo P1", "template_fallback": True}
