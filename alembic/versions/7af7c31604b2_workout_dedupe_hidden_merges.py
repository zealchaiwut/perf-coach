"""workout_dedupe_hidden_merges

#2354: workouts.hidden_at (soft hide for merged duplicate runs), workout_merges (undo log),
workout_dedupe_decisions (Keep both is remembered). Idempotent.

Revision ID: 7af7c31604b2
Revises: 6ac2e1e534e4
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

from helpers import column_exists, table_exists

revision: str = '7af7c31604b2'
down_revision: Union[str, Sequence[str], None] = '6ac2e1e534e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Fail fast instead of queueing behind an open transaction (a queued ALTER blocks every reader).
    op.execute("SET LOCAL lock_timeout = '4s'")
    if not column_exists("workouts", "hidden_at"):
        op.add_column("workouts", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))
    if not table_exists("workout_merges"):
        op.create_table(
            "workout_merges",
            sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("primary_id", pg.UUID(as_uuid=True), sa.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("secondary_id", pg.UUID(as_uuid=True), sa.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("undo_json", pg.JSONB, nullable=False),
            sa.Column("merged_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not table_exists("workout_dedupe_decisions"):
        op.create_table(
            "workout_dedupe_decisions",
            sa.Column("id", pg.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("workout_a_id", pg.UUID(as_uuid=True), sa.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("workout_b_id", pg.UUID(as_uuid=True), sa.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("decision", sa.String(20), nullable=False, server_default=sa.text("'keep_both'")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.UniqueConstraint("user_id", "workout_a_id", "workout_b_id", name="uq_workout_dedupe_pair"),
        )


def downgrade() -> None:
    if table_exists("workout_dedupe_decisions"):
        op.drop_table("workout_dedupe_decisions")
    if table_exists("workout_merges"):
        op.drop_table("workout_merges")
    if column_exists("workouts", "hidden_at"):
        op.drop_column("workouts", "hidden_at")
