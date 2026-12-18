"""One-off (#2216): re-estimate every draft planned session via the one estimator.

Usage: python scripts/reestimate_drafts.py [--apply]
Dry-run by default; prints a before/after report. --apply writes structure.target_tss.
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from backend.db import engine
from backend.models import PlannedSession
from backend.services.training_load import (
    estimate_historical_pace_and_tss, estimate_planned_session_metrics, intensity_tss,
    _planned_duration_minutes,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    db = Session(engine)
    baselines: dict = {}
    changed = 0
    try:
        rows = db.query(PlannedSession).filter(PlannedSession.plan_source == "draft").all()
        for r in rows:
            st = (r.session_type or "").lower()
            struct = r.structure if isinstance(r.structure, dict) else {}
            if st in ("rest", "race") or struct.get("race"):
                continue
            before = struct.get("target_tss")
            base = baselines.setdefault(str(r.user_id), estimate_historical_pace_and_tss(str(r.user_id), db))
            fresh = copy.deepcopy(struct)
            fresh.pop("target_tss", None)
            after = estimate_planned_session_metrics(base, st, fresh).get("estimated_tss")
            if after is None:
                dm = _planned_duration_minutes(st, struct)
                after = intensity_tss(st, struct, dm)
            if after is None or before is None or abs(float(before) - float(after)) < 0.5:
                continue
            changed += 1
            print(f"{r.planned_date} {r.name!r} user={r.user_id}: {before} -> {round(float(after), 1)}")
            if args.apply:
                new = dict(struct)
                new["target_tss"] = round(float(after), 1)
                r.structure = new
                flag_modified(r, "structure")
        if args.apply:
            db.commit()
        print(f"{changed} draft(s) {'updated' if args.apply else 'would change'} of {len(rows)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
