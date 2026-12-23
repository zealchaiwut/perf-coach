"""#2330 Repair planned and draft sessions whose stored duration, slot or name disagrees with their sections.

Done workouts (matched / done / skipped sessions) are not touched. Safe to run twice; prints a count.

    .venv/bin/python scripts/repair_session_types.py [--dry-run]
"""
from __future__ import annotations

import sys
from typing import Any, Optional


def repair_one(v2: dict, name: Optional[str], ladder_state: Optional[dict] = None) -> tuple[dict[str, Any], bool]:
    """({session_v2, name}, changed) for one session."""
    from backend.services import session_type as stp

    res = stp.apply_save(v2, name, old_v2=v2, ladder_state=ladder_state)
    changed = res["session_v2"] != v2 or res["name"] != name
    return {"session_v2": res["session_v2"], "name": res["name"]}, changed


def run(dry_run: bool = False) -> int:
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import PlannedSession
    from backend.services import ladder_state as ls

    count = 0
    with Session(engine) as db:
        states: dict = {}
        rows = db.query(PlannedSession).filter(
            PlannedSession.matched_workout_id.is_(None),
            PlannedSession.status.in_(("planned", "draft"))).all()
        for ps in rows:
            v2 = ps.session_v2
            if not isinstance(v2, dict) or not v2.get("sections") or v2.get("kind") not in ("run", "strength", "plyo"):
                continue
            if ps.user_id not in states:
                states[ps.user_id] = ls.get_state(db, ps.user_id)
            fixed, changed = repair_one(v2, ps.name, states[ps.user_id])
            if not changed:
                continue
            count += 1
            if not dry_run:
                ps.session_v2 = fixed["session_v2"]
                ps.structure = {**(ps.structure if isinstance(ps.structure, dict) else {}), **fixed["session_v2"]}
                ps.name = fixed["name"]
        if not dry_run:
            db.commit()
    print(f"{'would repair' if dry_run else 'repaired'} {count} session(s)")
    return count


if __name__ == "__main__":
    run(dry_run="--dry-run" in sys.argv)
