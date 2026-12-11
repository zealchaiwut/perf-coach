"""Backfill session_v2 (schema_version 2) and print a migration report.

Usage::

    ENVIRONMENT=uat python scripts/migrate_session_schema_v2.py [--dry-run] [--report out.json]

Idempotent: rows that already have session_v2 are left alone. Legacy columns
are untouched (read-only for one release).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session

from backend.db import engine
from backend.services.session_schema_migration import migrate


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--planned-only", action="store_true",
                    help="#2116: only backfill planned sessions incl. drafts (the second migration)")
    ap.add_argument("--report", help="write the JSON report to this path")
    args = ap.parse_args()
    with Session(engine) as s:
        if args.planned_only:
            from backend.services.session_sections import backfill_planned_sessions
            report = backfill_planned_sessions(s, dry_run=args.dry_run)
            if not args.dry_run:
                s.commit()
        else:
            report = migrate(s, dry_run=args.dry_run)
    text = json.dumps(report, indent=2)
    if args.report:
        Path(args.report).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
