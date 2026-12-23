"""recalc basic template strength minutes 2346

#2346: planned strength sessions that came from the basic template (``template_fallback``) get their minutes
and TSS recalculated by the one strength-time rule. Untouched drafts of the old three-exercise template also
get the fuller exercise list. Sessions the user kept or edited keep their exercises (only minutes / TSS follow
the sets). Done sessions (matched to a workout) are never touched. Idempotent.

Revision ID: 53b2b1ee1dbd
Revises: fbb8a1949a74
Create Date: 2026-12-23
"""
import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from helpers import table_exists

revision: str = "53b2b1ee1dbd"
down_revision: Union[str, None] = "fbb8a1949a74"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BASIC_RPE = 6  # slot_catalog.BASIC_TEMPLATE_RPE, copied so the migration stays stable
_OLD = {
    ("Back squat", "Romanian deadlift", "Plank"): "A_lower",
    ("Dumbbell bench press", "One-arm dumbbell row", "Dead bug"): "B_upper_core",
    ("Split squat", "Calf raise"): "light",
}


def _names(v2):
    return tuple(e.get("name") for s in (v2 or {}).get("sections") or [] if s.get("type") not in ("warmup", "cooldown")
                 for e in s.get("exercises") or [])


def upgrade() -> None:
    if not table_exists("planned_sessions"):
        return
    from backend.services.session_schema import strength_estimate
    from backend.services.template_slots import fallback_strength_spec

    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, plan_source, structure, session_v2 FROM planned_sessions "
        "WHERE session_type = 'strength' AND matched_workout_id IS NULL "
        "AND status IN ('draft', 'planned') AND session_v2 IS NOT NULL "
        "AND (structure->>'template_fallback' = 'true' OR session_v2->>'template_fallback' = 'true')")).fetchall()
    for r in rows:
        v2 = dict(r.session_v2 or {})
        st = dict(r.structure) if isinstance(r.structure, dict) else {}
        variant = _OLD.get(_names(v2))
        if variant and r.plan_source == "draft":  # untouched draft of the old basic template
            new = fallback_strength_spec(variant)
            main = new["sections"]
            keep = [s for s in v2.get("sections") or [] if s.get("type") in ("warmup", "cooldown")]
            wu = [s for s in keep if s["type"] == "warmup"]
            cd = [s for s in keep if s["type"] == "cooldown"]
            v2["sections"] = [s for s in wu[:1]] + [{**s, "name": "Main"} for s in main] + cd[:1]
        v2.pop("duration_minutes", None)
        v2.pop("target_tss", None)
        v2.setdefault("kind", "strength")
        # warm-up minutes are counted from the section: let the rule own them
        mins, tss = strength_estimate(v2["sections"], v2.get("target_rpe") or BASIC_RPE)
        if mins is None:
            continue
        v2["duration_minutes"], v2["target_tss"] = mins, float(tss)
        st.update({"sections": v2["sections"], "duration_minutes": mins, "target_tss": float(tss)})
        bind.execute(sa.text("UPDATE planned_sessions SET session_v2 = CAST(:v AS jsonb), "
                             "structure = CAST(:s AS jsonb) WHERE id = :i"),
                     {"v": json.dumps(v2), "s": json.dumps(st), "i": r.id})


def downgrade() -> None:
    pass  # recalculated values are derived; nothing to restore
