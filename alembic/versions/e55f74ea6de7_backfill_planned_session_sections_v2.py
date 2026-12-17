"""backfill_planned_session_sections_v2

Second schema 2 backfill (#2116): converts every planned session — drafts and
kept rows, past and future — that lacks sections. The first backfill (fb6ada8ab128
+ scripts/migrate_session_schema_v2.py) skipped drafts. Idempotent; the report
is written to docs/revamp/reports/2116-sections-migration-<rev>.json.
Dry run: ``scripts/migrate_session_schema_v2.py --planned-only --dry-run``.

Revision ID: e55f74ea6de7
Revises: 66ba92d27445
"""
import json
from pathlib import Path
from typing import Sequence, Union

from alembic import op
from sqlalchemy.orm import Session

from helpers import column_exists

revision: str = 'e55f74ea6de7'
down_revision: Union[str, Sequence[str], None] = '66ba92d27445'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("planned_sessions", "session_v2"):
        return
    from backend.services.session_sections import backfill_planned_sessions

    db = Session(bind=op.get_bind())
    report = backfill_planned_sessions(db)
    out = Path(__file__).resolve().parents[2] / "docs" / "revamp" / "reports"
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / f"2116-sections-migration-{revision}.json").write_text(json.dumps(report, indent=2))
    except OSError:
        pass
    print(json.dumps({k: report[k] for k in ("converted", "skipped_count", "examples")}))


def downgrade() -> None:
    if not column_exists("planned_sessions", "session_v2"):
        return
    from backend.services.session_sections import revert_backfill

    revert_backfill(Session(bind=op.get_bind()))
