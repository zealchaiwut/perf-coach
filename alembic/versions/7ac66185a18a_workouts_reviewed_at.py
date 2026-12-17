"""workouts reviewed_at (#2053)

Revision ID: 7ac66185a18a
Revises: 7d5ceaa9f935
Create Date: 2026-12-06 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7ac66185a18a'
down_revision: Union[str, Sequence[str], None] = '7d5ceaa9f935'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from helpers import column_exists
    if not column_exists("workouts", "reviewed_at"):
        op.add_column("workouts", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        # Backfill: before 30 Nov 2026, or with an RPE, counts as reviewed.
        op.execute(
            "UPDATE workouts SET reviewed_at = now() "
            "WHERE workout_date < DATE '2026-11-30' OR session_effort IS NOT NULL"
        )


def downgrade() -> None:
    from helpers import column_exists
    if column_exists("workouts", "reviewed_at"):
        op.drop_column("workouts", "reviewed_at")
