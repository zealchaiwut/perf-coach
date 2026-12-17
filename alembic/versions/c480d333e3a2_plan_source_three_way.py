"""plan_source_three_way: coach / draft / mine

Revision ID: c480d333e3a2
Revises: 492a3c484fda
Create Date: 2026-12-06

Adds planned_sessions.import_batch_id and maps plan_source onto three sources:
  * coach  - rows created by coach_week_import (stamped import_batch_id='legacy')
  * draft  - rows written by week_draft (status -> 'draft'), unmatched and still planned
  * mine   - everything else (legacy 'user' / 'support', accepted/done week_draft rows)

coach_week_import rows are told apart from week_draft rows by structure shape:
imports write run structures with a ``distance_km`` key and rest rows with no
structure; week_draft never does.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists, table_exists

revision: str = "c480d333e3a2"
down_revision: Union[str, Sequence[str], None] = "492a3c484fda"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_STATUSES = (
    "planned", "missed", "missed_auto", "missed_manual",
    "needs_review", "done_auto", "done_manual", "skipped",
)
_STATUSES_WITH_DRAFT = _STATUSES + ("draft",)


def _set_status_constraint(statuses) -> None:
    op.execute("ALTER TABLE planned_sessions DROP CONSTRAINT IF EXISTS ck_planned_sessions_status")
    allowed = ", ".join("'%s'" % s for s in statuses)
    op.execute(
        "ALTER TABLE planned_sessions ADD CONSTRAINT ck_planned_sessions_status "
        "CHECK (status IN (%s))" % allowed
    )


def _is_import_shape(session_type, structure) -> bool:
    if session_type == "rest":
        return structure is None
    return isinstance(structure, dict) and "distance_km" in structure


def upgrade() -> None:
    if not table_exists("planned_sessions"):
        return
    if not column_exists("planned_sessions", "import_batch_id"):
        op.add_column("planned_sessions", sa.Column("import_batch_id", sa.String(40), nullable=True))
    bind = op.get_bind()
    import json

    # status 'draft' must be allowed by ck_planned_sessions_status before rows are rewritten.
    if bind.dialect.name == "postgresql":
        _set_status_constraint(_STATUSES_WITH_DRAFT)

    rows = bind.execute(
        sa.text(
            "SELECT id, session_type, structure, status, matched_workout_id "
            "FROM planned_sessions WHERE plan_source = 'coach'"
        )
    ).fetchall()
    for rid, stype, struct, status, matched in rows:
        if isinstance(struct, str):
            try:
                struct = json.loads(struct)
            except ValueError:
                struct = None
        if _is_import_shape(stype, struct):
            bind.execute(
                sa.text("UPDATE planned_sessions SET import_batch_id = 'legacy' WHERE id = :i"),
                {"i": rid},
            )
        elif matched is None and (status or "planned") == "planned":
            bind.execute(
                sa.text("UPDATE planned_sessions SET plan_source = 'draft', status = 'draft' WHERE id = :i"),
                {"i": rid},
            )
        else:
            bind.execute(sa.text("UPDATE planned_sessions SET plan_source = 'mine' WHERE id = :i"), {"i": rid})
    bind.execute(
        sa.text("UPDATE planned_sessions SET plan_source = 'mine' WHERE plan_source IN ('user', 'support')")
    )


def downgrade() -> None:
    if not table_exists("planned_sessions"):
        return
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE planned_sessions SET plan_source = 'coach', status = 'planned' WHERE plan_source = 'draft'"))
    bind.execute(sa.text("UPDATE planned_sessions SET plan_source = 'user' WHERE plan_source = 'mine'"))
    if bind.dialect.name == "postgresql":
        _set_status_constraint(_STATUSES)
    if column_exists("planned_sessions", "import_batch_id"):
        op.drop_column("planned_sessions", "import_batch_id")
