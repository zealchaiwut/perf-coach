#!/usr/bin/env python3
"""#2234 repair: re-apply the load plan and drop snapshots after data changed outside the app.

    python scripts/recompute_load_plan.py --user-id <uuid> --dry-run
    python scripts/recompute_load_plan.py --all

Default is DRY-RUN (writes nothing). Pass --apply to write. (--dry-run is accepted
explicitly for clarity.) Prints before/after race_tss and target_tss per changed week.
"""
import argparse
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _snapshot(db, uid) -> dict:
    from backend.models import LoadPlanWeek

    return {
        r.week_start: (float(r.race_tss or 0), float(r.target_tss or 0))
        for r in db.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == uid).all()
    }


def recompute_user(db, uid, dry_run: bool = True) -> list[dict]:
    """Return changed weeks. Dry-run rolls back and never drops caches."""
    from backend.services import race_sync

    before = _snapshot(db, uid)
    race_sync.recompute_load_plan(db, uid)
    after = _snapshot(db, uid)
    changes = []
    for ws in sorted(set(before) | set(after)):
        b, a = before.get(ws), after.get(ws)
        if b != a:
            changes.append({"week_start": ws, "race_tss": (b[0] if b else None, a[0] if a else None),
                            "target_tss": (b[1] if b else None, a[1] if a else None)})
    if dry_run:
        db.rollback()
    else:
        db.commit()
        race_sync.drop_race_caches(uid)
    return changes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--user-id")
    g.add_argument("--all", action="store_true")
    m = ap.add_mutually_exclusive_group()
    m.add_argument("--dry-run", action="store_true", help="report only (the default)")
    m.add_argument("--apply", action="store_true", help="write changes")
    args = ap.parse_args(argv)
    dry = not args.apply

    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import User

    with Session(engine) as db:
        if args.all:
            uids = [r[0] for r in db.query(User.id).filter(User.is_active.is_(True)).all()]
        else:
            uids = [uuid.UUID(args.user_id)]
        print(f"{'DRY-RUN' if dry else 'APPLY'}: {len(uids)} user(s)")
        for uid in uids:
            for c in recompute_user(db, uid, dry_run=dry):
                print(f"{uid} {c['week_start']} race_tss {c['race_tss'][0]} -> {c['race_tss'][1]}  "
                      f"target_tss {c['target_tss'][0]} -> {c['target_tss'][1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
