#!/usr/bin/env python3
"""#2185 one-shot backfill: link each unlinked race to its race-day run.

Run once by the operator AFTER `alembic upgrade head` (migration 7f0bd31f08e0).

    python scripts/backfill_race_links.py --env uat --dry-run     # report only
    python scripts/backfill_race_links.py --env uat               # write
    python scripts/backfill_race_links.py --env uat --user-id <UUID>

Uses race_roles.auto_link_races, the same owner as sync and workout create.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run(session, user_ids, dry_run: bool) -> list[tuple]:
    from backend.services.race_roles import auto_link_races

    out = []
    for uid in user_ids:
        pairs = auto_link_races(session, uid)
        # Format while the rows are still attached: a dry-run rollback expires them.
        out.extend((uid, r.name, r.race_date, w.name, w.distance_km) for r, w in pairs)
    if dry_run:
        session.rollback()
    else:
        session.commit()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", default="uat", choices=["uat", "prd"])
    ap.add_argument("--user-id", default=None)
    ap.add_argument("--dry-run", action="store_true", help="report what would link, write nothing")
    a = ap.parse_args()
    os.environ.setdefault("ENVIRONMENT", a.env)
    from dotenv import load_dotenv

    load_dotenv()
    from sqlalchemy.orm import Session

    from backend.db import engine
    from backend.models import User

    with Session(engine) as s:
        ids = [__import__("uuid").UUID(a.user_id)] if a.user_id else [u.id for u in s.query(User).all()]
        rows = run(s, ids, a.dry_run)
    for uid, race_name, race_date, run_name, km in rows:
        print(f"{'WOULD LINK' if a.dry_run else 'LINKED'} race '{race_name}' {race_date} <- '{run_name}' {km} km (user {uid})")
    print(f"{len(rows)} race(s) {'would be ' if a.dry_run else ''}linked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
